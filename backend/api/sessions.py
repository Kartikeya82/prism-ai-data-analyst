"""A conversation about one uploaded dataset or SQLite table. Sessions live in memory."""

import time
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

import openai
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints

from backend.api.connections import describe_table
from backend.data import origins, registry, versions
from backend.db import sqlite
from backend.execution.sandbox import ExecutionError
from orchestration import graph
from orchestration.llm.provider import MissingApiKey
from orchestration.refusal import refusal
from orchestration.response import plain, views, why
from orchestration.routing import time_series
from orchestration.suggest import examples, graph_question, is_bare_graph, suggest
from orchestration.tools import cleaning_tools, combine_tools, transform_tools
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
    engine: Literal["auto", "spark"] = "auto"  # "spark": the person asked for it


class CleaningRequest(BaseModel):
    approved: list[str]


class CombineRequest(BaseModel):
    kind: Literal["join", "stack"]
    others: list[str]  # dataset ids to combine with the conversation's own
    key: str | None = None


class CombineChoice(BaseModel):
    mode: Literal["inner", "left", "outer"] | None = None  # for a join
    on_mismatch: Literal["drop", "fill_null"] | None = None  # for a stack


def _could_not(question: str, schema: dict):
    """The reply when no query or analysis can be made of a question: what to name, and the nearest
    question Prism does understand, offered as a button."""
    said = "Prism could not turn that question into a query or analysis of this data."
    if ask := graph_question(question, schema):
        said = ask
    if nearest := suggest(question, schema):
        # The browser shows the suggestion as a button; nothing is run until it is clicked.
        return JSONResponse(
            {"detail": f"{said} Did you mean the question below?", "suggestion": nearest},
            status_code=422,
        )
    raise HTTPException(
        422, f"{said} Try naming the columns to use, for example {examples(schema)}."
    )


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
    if last and plain.asks_follow_up(request.message):
        # "explain this simply": the last answer again, reworded; nothing is run again.
        reworded = plain.follow_up(request.message, last)
        return {**reworded, "answer_id": uuid4().hex}
    if said := refusal(request.message, names):
        return JSONResponse({"detail": said, "declined": True}, status_code=422)
    if is_bare_graph(request.message):  # nothing to draw is named: ask, do not guess a column
        return _could_not(request.message, schema)
    over_time = time_series(request.message, schema)
    if isinstance(over_time, str):
        raise HTTPException(422, over_time)
    # Totals per period of a sample would be a fraction of the real ones; averages are not.
    if (
        over_time
        and origins.sample_note(source.get("dataset_id", ""))
        and graph.series_options(request.message).get("how") != "mean"
    ):
        return JSONResponse(
            {
                "detail": "Adding up rows over time needs the whole table, and this is a random sample of it. "
                "Export the table as CSV and load it, or ask for the average.",
                "declined": True,
            },
            status_code=422,
        )
    answer_id = uuid4().hex
    began = time.monotonic()
    try:
        response = graph.run(
            {
                "source": source,
                "dataset_schema": schema,
                "question": request.message,
                "conversation_history": session["history"],
                "answer_id": answer_id,
                "engine": request.engine,
            }
        )
    except graph.NoQuery:
        return _could_not(request.message, schema)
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
    response["seconds"] = round(
        time.monotonic() - began, 1
    )  # the whole answer, model calls included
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


def _file_session(session_id: str) -> tuple[dict, str]:
    session = SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(
            404, "That conversation has ended, probably because the backend restarted. Ask again."
        )
    if "dataset_id" not in session["source"]:
        raise HTTPException(422, "Combining works on files. A database table is never changed.")
    return session, session["source"]["dataset_id"]


def _failed(error: Exception) -> HTTPException:
    said = str(error).removeprefix("ValueError: ")
    return HTTPException(422, f"The tables could not be combined: {said}")


@router.post("/{session_id}/combine")
def preview_combine(session_id: str, request: CombineRequest):
    """What joining or stacking would do. Nothing is written until the user approves it."""
    session, dataset_id = _file_session(session_id)
    ids = [dataset_id, *request.others]
    if not request.others or len(set(ids)) != len(ids):
        raise HTTPException(422, "Choose another table.")
    if request.kind == "join" and len(ids) != 2:
        raise HTTPException(422, "A join takes two tables.")
    records = [registry.get(i) for i in ids]
    if any(r is None or not Path(r["path"]).exists() for r in records):
        raise HTTPException(404, GONE)
    try:
        if request.kind == "join":
            given = {"key": request.key} if request.key else {}
            found = combine_tools.preview_join(
                {"left_id": dataset_id, "right_id": request.others[0], **given}
            )
        else:
            found = combine_tools.stack_files({"dataset_ids": ids, "on_mismatch": "ask"})
    except (ExecutionError, LookupError) as error:
        raise _failed(error) from None
    plan_id = uuid4().hex
    session.setdefault("combines", {})[plan_id] = {
        "kind": request.kind,
        "ids": ids,
        "key": found.get("key"),
        "right_key": next(
            (
                c["right_column"]
                for c in found.get("candidates", [])
                if c["column"] == found.get("key")
            ),
            None,
        ),
        "names": [r["name"] for r in records],
    }
    return {"plan_id": plan_id, "names": [r["name"] for r in records], **found}


@router.post("/{session_id}/combine/{plan_id}")
def apply_combine(session_id: str, plan_id: str, request: CombineChoice):
    """Builds the approved join or stack as a new dataset, which the conversation then uses."""
    session, dataset_id = _file_session(session_id)
    plan = session.get("combines", {}).get(plan_id)
    if plan is None or plan["ids"][0] != dataset_id:
        raise HTTPException(404, PLAN_GONE)
    join = plan["kind"] == "join"
    if join and (plan["key"] is None or request.mode is None):
        raise HTTPException(422, "Choose how to join the tables.")

    new_id = uuid4().hex
    target = sqlite.STORE / "uploads" / f"{new_id}.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    stems = [versions.stem_of(n) for n in plan["names"]]
    try:
        if join:
            out = combine_tools.join_tables(
                {
                    "left_id": plan["ids"][0],
                    "right_id": plan["ids"][1],
                    "key": plan["key"],
                    "mode": request.mode,
                    "target": str(target),
                }
            )
        else:
            out = combine_tools.stack_files(
                {
                    "dataset_ids": plan["ids"],
                    "on_mismatch": request.on_mismatch or "ask",
                    "target": str(target),
                }
            )
    except (ExecutionError, LookupError) as error:
        target.unlink(missing_ok=True)
        raise _failed(error) from None
    if out["schema"] is None:
        raise HTTPException(
            422, "The files have different columns. Choose to drop them or leave them empty."
        )
    verdict = out["validation"]
    if verdict["status"] == "fail":
        target.unlink(missing_ok=True)
        names = ", ".join(d["value"] for d in verdict["discrepancies"][:5])
        raise HTTPException(
            422,
            f"The combined table did not match the independent check ({names}), so it was not kept.",
        )

    if join:
        name = f"{stems[0]} joined with {stems[1]}"
        left, right = plan["names"]
        origin = {
            "left": left,
            "right": right,
            "key": plan["key"],
            "right_key": plan["right_key"],
            "mode": request.mode,
        }
        preview = out["preview"]
        unmatched = [
            f"{preview[side]:,} rows of {name} had no match."
            for side, name in [("left_unmatched", left), ("right_unmatched", right)]
            if preview[side]
        ]
        finding = " ".join(
            [f"Joined {left} and {right} on {plan['key']}: {out['rows']:,} rows."]
            + unmatched
            + preview["warnings"]
        )
        article = "a" if request.mode == "left" else "an"
        cited = (
            f"I ran {article} {request.mode} join with pandas on {plan['key']}, the column of the same "
            "name and type whose values overlap most or that you chose. Rows with an empty key "
            "match nothing."
        )
        if out["renamed"]:
            changed = ", ".join(f"{a} to {b}" for a, b in out["renamed"].items())
            cited += f" Columns of {right} whose names were taken were renamed: {changed}."
        table = {
            "columns": ["table", "rows", "matched", "without a match"],
            "rows": [
                [left, preview["left_rows"], preview["left_matched"], preview["left_unmatched"]],
                [
                    right,
                    preview["right_rows"],
                    preview["right_matched"],
                    preview["right_unmatched"],
                ],
            ],
        }
        checked = "the row count and the total of every numeric column matched the input tables"
    else:
        name = f"{stems[0]} stacked ({len(stems)} files)"
        files = list(out["rows_by_file"])
        origin = {"files": files, "on_mismatch": request.on_mismatch or "ask"}
        finding = (
            f"Stacked {len(files)} files into {out['rows']:,} rows. A source_file column says "
            "which file each row came from."
        )
        cited = "I put the files one under another with pandas and added a source_file column."
        if missing := [d["column"] for d in out["differences"] if d["missing_from"]]:
            done = "dropped" if request.on_mismatch == "drop" else "left empty where missing"
            cited += f" Columns not in every file were {done}: {', '.join(missing)}."
        if mixed := [d["column"] for d in out["differences"] if d["types"]]:
            cited += f" Types differ between files, and were detected again: {', '.join(mixed)}."
        table = {
            "columns": ["file", "rows"],
            "rows": [[f, n] for f, n in out["rows_by_file"].items()],
        }
        checked = "row counts, value counts and numeric totals matched each input file"
    table["row_count"] = len(table["rows"])

    registry.add(new_id, name, target, out["schema"])
    origins.add(new_id, plan["kind"], origin)
    session["source"] = {"dataset_id": new_id}
    session["history"], session["plans"], session["combines"] = [], {}, {}
    answer = {
        "answer_id": uuid4().hex,
        "tool": "join_tables" if join else "stack_files",
        "arguments": {k: v for k, v in request.model_dump().items() if v},
        "finding": f"{finding.strip()} Questions from now on use this table.",
        "finding_by_model": False,
        "finding_by_rule": True,
        "method_citation": cited,
        "code": views.combine_code({"kind": plan["kind"], **origin}),
        "validation": verdict["status"],
        "validation_note": f"{len(verdict['checked_values'])} checks passed: {checked}.",
        "checks": {"checked": len(verdict["checked_values"]), "discrepancies": []},
        "result": table,
        "tables": [],
        "sections": None,
        "cleaning": None,
        "plan_id": None,
        "report_url": None,
        "charts": [],
        "dataset": {"dataset_id": new_id, "name": name, "schema": out["schema"]},
    }
    session["last"] = {**answer, "question": "Combine these tables"}
    mlflow_logger.submit(
        {
            "question": "Join two tables" if join else "Stack files",
            "answer_id": answer["answer_id"],
            "source": {"dataset_id": new_id},
            "dataset_schema": out["schema"],
            "current_plan": {"planned_by": "rule"},
            "response": answer,
        }
    )
    return answer
