"""Answers "why did you use that method?" from the previous answer, without calling a model."""

import re
from difflib import get_close_matches

ASKS_WHY = re.compile(r"\b(why|how come|explain|which method|what method)\b", re.IGNORECASE)
NAMES_METHOD = re.compile(
    r"\b(pearson|spearman|iqr|z[- ]?scores?|method|normality|normal)\b"
    r"|\byou\b.*\b(appl(y|ied)|use[d]?|chose|choose|pick(ed)?)\b",
    re.IGNORECASE,
)


METHOD_WORDS = ["pearson", "spearman", "correlation", "outlier", "method", "normality"]


def _misspelt(question: str) -> bool:
    """A word one or two letters off a method name, such as "spearson"."""
    return any(
        get_close_matches(word, METHOD_WORDS, n=1, cutoff=0.75)
        for word in re.findall(r"[a-z]{6,}", question.lower())
    )


def asks_why(question: str) -> bool:
    return bool(
        ASKS_WHY.search(question) and (NAMES_METHOD.search(question) or _misspelt(question))
    )


def explain(last: dict) -> dict:
    """The previous answer restated as its method: what was done, and the rule that chose it."""
    answer = {key: value for key, value in last.items() if key != "question"}
    return {
        **answer,
        "finding": last["method_citation"],
        "finding_by_model": False,
        "finding_by_rule": False,
        "result": None,
        "tables": [],
        "charts": [],
        "sections": None,
        "report_url": None,
    }
