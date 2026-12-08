"""A conversation about one uploaded dataset or SQLite table. Sessions live in memory."""

from pathlib import Path
from typing import Annotated
from uuid import uuid4

import openai
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints

from backend.api.connections import describe_table
from backend.data import registry, versions
from backend.db import sqlite
from backend.execution.sandbox import ExecutionError
from orchestration import graph
from orchestration.llm.provider import MissingApiKey
from orchestration.refusal import refusal
from orchestration.response import views, why
from orchestration.suggest import suggest
from orchestration.tools import cleaning_tools, transform_tools
from orchestration.tracking import mlflow_logger

router = APIRouter(prefix="/sessions")
SESSIONS: dict[str, dict] = {}
GONE = "That dataset is not here. Load the file again."
PLAN_GONE = "This plan has expired. Ask for it again."
DATABASE_GONE = "That database is not there any more. Connect to it again."


class SessionRequest(BaseModel):
    dataset_id: str | None = None
    database: str | None = None  # the path of a SQLite file
    table: str | None = None


class MessageRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class CleaningRequest(BaseModel):
    approved: list[str]


@router.post("", status_code=201)
def create(request: SessionRequest):
    given = request.model_dump(exclude_none=True)
    if given.keys() == {"dataset_id"}:
        if registry.get(request.dataset_id) is None:
            raise HTTPException(404, GONE)
        session = {"source": given}
    elif given.keys() == {"database", "table"}:
        # Described here rather than taken from the browser.
        found = describe_table(request.database, request.table)
        source = {"database": found["database"]["path"], "table": request.table}
        session = {"source": source, "schema": found["schema"]}
    else:
        raise HTTPException(422, "Give a dataset_id, or a database and a table.")
    session_id = uuid4().hex
    SESSIONS[session_id] = {**session, "history": []}
    return {"session_id": session_id}


@router.post("/{session_id}/message")
def message(session_id: str, request: MessageRequest):
    session = SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(
            404, "That conversation has ended, probably because the backend restarted. Ask again."
        )
    source = session["source"]
    if "dataset_id" in source:
        record = registry.get(source["dataset_id"])
        if record is None or not Path(record["path"]).exists():
            raise HTTPException(404, GONE)
        schema = record["schema"]
    else:
        if not Path(source["database"]).is_file():
            raise HTTPException(404, DATABASE_GONE)
        schema = session["schema"]
    last = session.get("last")
    names = [c["name"] for c in schema["columns"]]
    if last and why.asks_why(request.message, names):
        return {**why.explain(last), "answer_id": uuid4().hex}
    if said := refusal(request.message, names):
        raise HTTPException(422, said)
    answer_id = uuid4().hex
    try:
        response = graph.run(
            {
                "source": source,
                "dataset_schema": schema,
                "question": request.message,
                "conversation_history": session["history"],
                "answer_id": answer_id,
            }
        )
    except graph.NoQuery:
        said = "Prism could not turn that question into a query or analysis of this data."
        if nearest := suggest(request.message, schema):
            # The browser shows the suggestion as a button; nothing is run until it is clicked.
            return JSONResponse(
                {"detail": f"{said} Did you mean the question below?", "suggestion": nearest},
                status_code=422,
            )
        raise HTTPException(422, f"{said} Try naming the columns to use.") from None
    except MissingApiKey as error:
        raise HTTPException(503, str(error)) from None
    # Provider messages are not passed on: some repeat part of the key.
    except openai.RateLimitError:
        raise HTTPException(
            429, "The model provider's rate limit was reached. Wait a minute and ask again."
        ) from None
    except openai.APIStatusError as error:
        raise HTTPException(
            502, f"The model provider refused the request (HTTP {error.status_code})."
        ) from None
    except openai.APIError:
        raise HTTPException(502, "Could not reach the model provider.") from None
    response["answer_id"] = answer_id
    if response.get("sections"):
        label = (
            f"the table {source['table']} in {Path(source['database']).name}"
            if "table" in source
            else (record["name"] if "dataset_id" in source else "")
        )
        session["report"] = {"subtitle": label, "sections": response["sections"]}
        response["report_url"] = f"/sessions/{session_id}/report"
    if response.get("cleaning") and response["cleaning"]["steps"] and "dataset_id" in source:
        plan_id = uuid4().hex
        session.setdefault("plans", {})[plan_id] = {
            "dataset_id": source["dataset_id"],
            "tool": response["tool"],
            "steps": response["cleaning"]["steps"],  # the server's copy: the browser sends only ids
        }
        response["plan_id"] = plan_id
    if response["result"] is not None:
        turn = {key: response[key] for key in ("tool", "arguments")}
        session["history"].append({"question": request.message, **turn})
        session["last"] = {**response, "question": request.message}
    return response


@router.post("/{session_id}/cleaning/{plan_id}")
def apply_cleaning(session_id: str, plan_id: str, request: CleaningRequest):
    """Applies the steps the user ticked, saves the result as a new version of the dataset and
    makes it the one this conversation uses from now on."""
    session = SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(
            404, "That conversation has ended, probably because the backend restarted. Ask again."
        )
    plan = session.get("plans", {}).get(plan_id)
    if plan is None or session["source"].get("dataset_id") != plan["dataset_id"]:
        raise HTTPException(404, PLAN_GONE)
    known = {step["id"] for step in plan["steps"]}
    if unknown := set(request.approved) - known:
        raise HTTPException(422, f"Unknown steps: {', '.join(sorted(unknown))}.")
    chosen = [step for step in plan["steps"] if step["id"] in request.approved]
    if not chosen:
        raise HTTPException(422, "Choose at least one step to apply.")

    parent = plan["dataset_id"]
    new_id = uuid4().hex
    number, name = versions.next_name(parent)
    target = sqlite.STORE / "uploads" / f"{new_id}.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        apply = (
            cleaning_tools.apply_cleaning_plan
            if plan["tool"] == "propose_cleaning_plan"
            else transform_tools.apply_transformations
        )
        out = apply({"dataset_id": parent, "steps": chosen, "target": str(target)})
    except (ExecutionError, ValueError, LookupError) as error:
        target.unlink(missing_ok=True)
        raise HTTPException(422, f"The steps did not run: {error}") from None
    verdict = out["validation"]
    if verdict["status"] == "fail":
        target.unlink(missing_ok=True)
        names = ", ".join(d["value"] for d in verdict["discrepancies"][:5])
        raise HTTPException(
            422,
            f"The cleaned data did not match the independent check ({names}), so no new version was made.",
        )
    registry.add(new_id, name, target, out["schema"])
    versions.add(new_id, parent, out["applied"], out["rows_before"], out["rows_after"])
    session["source"] = {"dataset_id": new_id}
    session["history"] = []  # earlier questions may name columns that are gone
    session["plans"] = {}

    applied = out["applied"]
    record = registry.get(new_id)
    table = {
        "columns": ["version", "step", "what was done"],
        "rows": [
            [f"v{v['number']}", step["id"], step["citation"]]
            for v in versions.history(new_id)
            for step in v["steps"]
        ],
    }
    table["row_count"] = len(table["rows"])
    answer = {
        "answer_id": uuid4().hex,
        "tool": "apply_cleaning_plan",
        "arguments": {"approved": request.approved},
        "finding": (
            f"Saved {name}: {out['rows_before']:,} rows became {out['rows_after']:,} "
            f"after {len(applied)} step{'s' if len(applied) != 1 else ''}. "
            "Questions from now on use this version."
        ),
        "finding_by_model": False,
        "finding_by_rule": True,
        "method_citation": " ".join(step["citation"] for step in applied),
        "code": views.cleaning_code(applied),
        "validation": verdict["status"],
        "validation_note": (
            f"{len(verdict['checked_values'])} checks passed: every step was replayed with pandas and "
            "the resulting table, the figures of each step and the saved file matched."
            + (
                " How many values a conversion could not read comes from pandas alone and is not cross-checked."
                if any(step["kind"].startswith("cast") for step in applied)
                else ""
            )
        ),
        "checks": {"checked": len(verdict["checked_values"]), "discrepancies": []},
        "result": table,
        "tables": [],
        "sections": None,
        "cleaning": None,
        "plan_id": None,
        "report_url": None,
        "charts": [],
        "dataset": {"dataset_id": new_id, "name": name, "schema": record["schema"]},
        "version": {
            "number": number,
            "parent_id": parent,
            "rows_before": out["rows_before"],
            "rows_after": out["rows_after"],
        },
    }
    session["last"] = {**answer, "question": "Clean this dataset"}
    # Applying steps changes the data, so it belongs in the history with the questions.
    mlflow_logger.submit(
        {
            "question": f"Apply {len(applied)} step{'s' if len(applied) != 1 else ''}",
            "answer_id": answer["answer_id"],
            "source": {"dataset_id": new_id},
            "dataset_schema": record["schema"],
            "current_plan": {"planned_by": "rule"},
            "response": answer,
        }
    )
    return answer
