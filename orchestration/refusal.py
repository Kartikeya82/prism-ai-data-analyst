"""Refuses, by rule and before any model call, questions no tool can answer. Without this a model
may run the nearest thing, such as monthly totals for a forecast, and it looks like an answer."""

import re

REFUSALS = [
    (
        r"\bwhat (would happen )?if\b|\bwhat happens if\b|\bsuppose\b|\bhypothetically\b",
        "Prism does not answer what-if questions: the result would rest on assumptions that are "
        "not in your data. You can ask what the data shows now.",
    ),
    (
        r"\bforecast\w*|\bpredict\w*\b.*\b(next|future|coming|upcoming)\b"
        r"|\b(what|how \w+) will\b|\bnext (week|month|quarter|year)s?\b"
        r"|\b(for|in|over) the (next|coming|upcoming)\b",
        "Forecasting is not available yet. You can ask about the past instead, for example the "
        "total of a column by month.",
    ),
    (
        r"\bwhy (did|does|do|is|are|was|were|has|have)\b(?!\s+(you|u|prism)\b)"
        r"|\bwhat (caused|causes|made)\b|\bcaused by\b|\bcause of\b",
        "Prism does not say why something happened: the data can show what changed, not its causes. "
        "Ask what changed, or which columns move together.",
    ),
]


def _plain(text: str) -> str:
    return re.sub(r"[\s_]+", " ", text.lower())


def refusal(question: str, columns: list[str]) -> str | None:
    """What to say instead of answering, or None if the question may go ahead."""
    text = _plain(question)
    # A column called "forecast" is data to ask about, not a request.
    for name in sorted(columns, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(_plain(name))}(?!\w)", " ", text)
    return next((said for pattern, said in REFUSALS if re.search(pattern, text)), None)
