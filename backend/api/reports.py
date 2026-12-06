"""Downloading the last full report of a conversation."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from backend.api.sessions import SESSIONS
from backend.reporting.html_report import render_html

router = APIRouter()


@router.get("/sessions/{session_id}/report")
def report(session_id: str):
    session = SESSIONS.get(session_id)
    if session is None or "report" not in session:
        raise HTTPException(404, "There is no report yet. Ask Prism to perform an EDA first.")
    page = render_html(
        "Prism EDA report", session["report"]["subtitle"], session["report"]["sections"]
    )
    # A fixed file name: nothing from the data reaches a header.
    return HTMLResponse(
        page, headers={"Content-Disposition": 'attachment; filename="prism-eda-report.html"'}
    )
