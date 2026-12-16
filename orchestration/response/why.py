"""Answers "why did you use that method?" from the previous answer, without calling a model."""

import re
from difflib import get_close_matches

ASKS_WHY = re.compile(
    r"\b(why|how come|explain|(which|what) (method|correlation|test|rule|outlier|kind of))\b",
    re.IGNORECASE,
)
NAMES_METHOD = re.compile(
    r"\b(pearson|spearman|iqr|z[- ]?scores?|method|normality|normal|welch|student|mann|whitney|kruskal|anova|chi[- ]?squared|levene|t-test|ols|vif|regression|logistic|random forest|xgboost|cross[- ]validation)\b"
    r"|\b(you|u)\b.*\b(appl(y|ied)|use[d]?|chose|choose|pick(ed)?|run|ran)\b",
    re.IGNORECASE,
)


METHOD_WORDS = ["pearson", "spearman", "correlation", "outlier", "method", "normality"]


def _misspelt(question: str) -> bool:
    """A word one or two letters off a method name, such as "spearson"."""
    return any(
        get_close_matches(word, METHOD_WORDS, n=1, cutoff=0.75)
        for word in re.findall(r"[a-z]{6,}", question.lower())
    )


METHOD_NAMES = re.compile(
    r"\b(pearson|spearman|iqr|z[- ]?scores?|welch|mann[- ]whitney|kruskal|anova|chi[- ]?squared)\b",
    re.IGNORECASE,
)


def asks_why(question: str, columns: list[str] = ()) -> bool:
    """A "why" about the method, or a bare question that names a method and no column of the
    data ("you used spearman or pearson"): those ask about the last answer, not about the data."""
    if ASKS_WHY.search(question) and (NAMES_METHOD.search(question) or _misspelt(question)):
        return True
    text = re.sub(r"[\s_]+", " ", question.lower())
    named = any(re.sub(r"[\s_]+", " ", name.lower()) in text for name in columns)
    return bool(METHOD_NAMES.search(question)) and not named


def explain(last: dict) -> dict:
    """The previous answer restated as its method: what was done, and the rule that chose it."""
    answer = {key: value for key, value in last.items() if key != "question"}
    return {
        **answer,
        "finding": last["method_citation"],
        "finding_by_model": False,
        "finding_by_rule": False,
        "warning": None,
        "result": None,
        "tables": [],
        "charts": [],
        "sections": None,
        "cleaning": None,
        "plan_id": None,
        "report_url": None,
    }
