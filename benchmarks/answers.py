"""Asks Prism every question of the known-answer set and scores it twice: did it reach the right
tool, and is the answer right.

    python -m benchmarks.answers            # replay: the model's recorded choices, no network
    python -m benchmarks.answers --live     # ask the model in .env, and record what it chose

Replay is what CI runs: rules, tools, SQL and checks all run for real, and only the model's choice
of tool is read from plans.json (taken from the last live run). It guards the code, not the model.
The live run is the accuracy of the whole product on that day with that model.

Only the model's choice is under test: the wording of findings is not asked for or scored (their
numbers are already checked against the result by orchestration/response/findings.py).
"""

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DATA = ROOT / "data" / "demo_orders.csv"
PLANS = ROOT / "benchmarks" / "plans.json"
LAST_LIVE = ROOT / "benchmarks" / "accuracy.json"
TRIES = 6  # a rate-limited question is asked again after a minute


def rows_match(shown: list, truth: list) -> bool:
    """The same number of rows, and every expected row's values somewhere in one shown row. Extra
    columns are allowed; row order is not compared."""

    def same(a, b) -> bool:
        if isinstance(b, bool) or isinstance(a, str) or isinstance(b, str):
            return str(a) == str(b)
        return a is not None and abs(float(a) - float(b)) <= 1e-6 * max(abs(float(b)), 1.0)

    def holds(row: list, expected: list) -> bool:
        left = list(row)
        for value in expected:
            found = next((i for i, v in enumerate(left) if same(v, value)), None)
            if found is None:
                return False
            left.pop(found)
        return True

    if len(shown) != len(truth):
        return False
    left = list(shown)
    for expected in truth:
        found = next((i for i, row in enumerate(left) if holds(row, expected)), None)
        if found is None:
            return False
        left.pop(found)
    return True


def score(question: dict, status: int, body: dict, df: pd.DataFrame) -> tuple[bool, bool]:
    """(right tool, right answer)"""
    if question["kind"] == "refuse":
        refused = status == 422 and bool(body.get("declined"))
        return refused, refused
    if status != 200:
        return False, False
    tool = body.get("tool") == question["tool"]
    if not body.get("result") or body.get("validation") == "fail":
        return tool, False
    try:
        if question["kind"] == "sql":
            right = rows_match(body["result"]["rows"], question["truth"](df))
        else:
            right = tool and bool(question["check"](df, body))
    except (KeyError, IndexError, TypeError, ValueError, StopIteration):
        right = False  # the answer does not have the shape the right one would have
    return tool, bool(right)


class Replay:
    """Stands in for the model: gives the recorded choice for the question being asked."""

    def __init__(self, plans: dict):
        self.plans, self.question = plans, ""

    def __call__(self, messages, tools, tier):
        call = self.plans.get(self.question) if tier == "light" else None
        return {"content": None, "tool_calls": [call] if call else []}


class Live:
    """The real model for the choice of tool; no wording of findings is asked for."""

    def __init__(self, complete):
        self.complete, self.question, self.plans, self.seconds = complete, "", {}, []

    def __call__(self, messages, tools, tier):
        if tier != "light":
            return {"content": None, "tool_calls": []}
        began = time.monotonic()
        reply = self.complete(messages, tools, tier)
        self.seconds.append(time.monotonic() - began)
        calls = reply["tool_calls"]
        self.plans[self.question] = (
            {"name": calls[0]["name"], "arguments": calls[0]["arguments"]} if calls else None
        )
        return reply


def run(live: bool = False, only: set | None = None, say=print) -> dict:
    """Every question, in a conversation of its own, on a throwaway copy of the app's storage."""
    from fastapi.testclient import TestClient

    from backend.db import sqlite
    from backend.main import app
    from benchmarks.questions import questions
    from orchestration import graph
    from orchestration.tracking import mlflow_logger

    kept = (sqlite.STORE, graph.complete, mlflow_logger.ENABLED)
    sqlite.STORE = Path(tempfile.mkdtemp(prefix="prism-answers-"))
    mlflow_logger.ENABLED = False
    recorded = json.loads(PLANS.read_text()) if PLANS.exists() else {}
    model = Live(graph.complete) if live else Replay(recorded)
    graph.complete = model
    graph.PLANS.clear()
    graph.FINDINGS.clear()
    try:
        client = TestClient(app, base_url="http://localhost")
        df = pd.read_csv(DATA)
        dataset = client.post(
            "/datasets/upload", files={"file": (DATA.name, DATA.read_bytes())}
        ).json()
        results = []
        for question in questions():
            if only and question["id"] not in only:
                continue
            model.question = question["question"]
            for attempt in range(TRIES):
                session = client.post("/sessions", json={"dataset_id": dataset["dataset_id"]})
                reply = client.post(
                    f"/sessions/{session.json()['session_id']}/message",
                    json={"message": question["question"]},
                )
                if reply.status_code != 429 or attempt == TRIES - 1:
                    break
                time.sleep(61)
            body = reply.json()
            if reply.status_code in (429, 502, 503):
                raise RuntimeError(f"The model could not be used: {body.get('detail')}")
            tool, answer = score(question, reply.status_code, body, df)
            results.append(
                {
                    "id": question["id"],
                    "question": question["question"],
                    "expected_tool": question["tool"],
                    "tool": body.get("tool") or ("refuse" if body.get("declined") else None),
                    "tool_right": tool,
                    "answer_right": answer,
                    "seconds": body.get("seconds"),
                }
            )
            if not (tool and answer):
                say(
                    f"{question['id']} {question['question']!r}: tool {results[-1]['tool']} "
                    f"(expected {question['tool']}), answer {'right' if answer else 'wrong'}"
                )
    finally:
        sqlite.STORE, graph.complete, mlflow_logger.ENABLED = kept
    total = len(results)
    summary = {
        "questions": total,
        "tool_right": sum(r["tool_right"] for r in results),
        "answer_right": sum(r["answer_right"] for r in results),
    }
    summary["tool_accuracy"] = round(summary["tool_right"] / total, 3)
    summary["answer_accuracy"] = round(summary["answer_right"] / total, 3)
    return {
        "summary": summary,
        "results": results,
        "plans": model.plans if live else None,
        "model_seconds": model.seconds if live else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--only", nargs="+", help="question ids")
    args = parser.parse_args()
    out = run(args.live, set(args.only) if args.only else None, lambda s: print(s, flush=True))
    print(json.dumps(out["summary"], indent=2))
    if args.live and not args.only:
        from orchestration.llm.provider import provider_for

        PLANS.write_text(json.dumps(out["plans"], indent=1, sort_keys=True) + "\n")
        waits = sorted(out["model_seconds"])
        LAST_LIVE.write_text(
            json.dumps(
                {
                    "date": time.strftime("%Y-%m-%d"),
                    "model": provider_for("light")[0],  # the name only
                    "median_model_seconds": round(waits[len(waits) // 2], 2) if waits else None,
                    **out["summary"],
                    "wrong": [
                        {
                            k: r[k]
                            for k in ("id", "question", "expected_tool", "tool", "answer_right")
                        }
                        for r in out["results"]
                        if not (r["tool_right"] and r["answer_right"])
                    ],
                },
                indent=1,
            )
            + "\n"
        )
        print(f"recorded {len(out['plans'])} plans and {LAST_LIVE.name}")


if __name__ == "__main__":
    main()
