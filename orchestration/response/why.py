"""Answers "why did you use that method?" from the previous answer, without calling a model."""

import re

ASKS_WHY = re.compile(r"\b(why|how come|explain|which method|what method)\b", re.IGNORECASE)
NAMES_METHOD = re.compile(
    r"\b(pearson|spearman|iqr|z[- ]?scores?|method|normality|normal)\b"
    r"|\byou\b.*\b(appl(y|ied)|use[d]?|chose|choose|pick(ed)?)\b",
    re.IGNORECASE,
)


def asks_why(question: str) -> bool:
    return bool(ASKS_WHY.search(question) and NAMES_METHOD.search(question))


def explain(last: dict) -> dict:
    """The previous answer restated as its method: what was done, and the rule that chose it."""
    answer = {key: value for key, value in last.items() if key != "question"}
    return {
        **answer,
        "finding": f"That was for your question \u201c{last['question']}\u201d. {last['method_citation']}",
        "finding_by_model": False,
        "result": None,
        "tables": [],
        "charts": [],
        "sections": None,
        "report_url": None,
    }
