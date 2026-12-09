"""Downloading the last full report of a conversation, and a plain-English summary of it."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from starlette.concurrency import run_in_threadpool

from backend.api.sessions import SESSIONS
from backend.reporting.html_report import _escape, render_html
from orchestration.response import plain

router = APIRouter()

SUMMARY_LABEL = (
    "Plain-English summary, reworded by the model from the notes under each section. "
    "It states no figure those notes do not."
)


def _report(session_id: str) -> dict:
    session = SESSIONS.get(session_id)
    if session is None or "report" not in session:
        raise HTTPException(404, "There is no report yet. Ask Prism to perform an EDA first.")
    return session["report"]


@router.get("/sessions/{session_id}/report")
def report(session_id: str):
    found = _report(session_id)
    summary = found.get("summary")
    before = (
        f'<section><h2>In plain English</h2><p class="finding">{_escape(summary)}</p>'
        f'<p class="when">{_escape(SUMMARY_LABEL)}</p></section>'
        if summary
        else ""
    )
    page = render_html("Prism EDA report", found["subtitle"], found["sections"], before=before)
    # A fixed file name: nothing from the data reaches a header.
    return HTMLResponse(
        page, headers={"Content-Disposition": 'attachment; filename="prism-eda-report.html"'}
    )


@router.post("/sessions/{session_id}/report/summary")
async def summary(session_id: str):
    """The plain-English summary, written by the model from the section notes (never the data)."""
    found = _report(session_id)
    text = await run_in_threadpool(plain.summarise, found["sections"])
    if text is None:
        raise HTTPException(
            502,
            "The model could not write a summary that stays within the report's figures. "
            "The notes under each section are the plain-English version.",
        )
    found["summary"] = text
    return {"summary": text, "label": SUMMARY_LABEL}
