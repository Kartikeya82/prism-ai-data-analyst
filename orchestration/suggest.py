"""'Did you mean ...?' for a question Prism could not read, usually a typing slip. It compares the
question with the phrases Prism understands by rule, with the column names put in; it only suggests,
it never runs a guess."""

import re
from difflib import get_close_matches

CUTOFF = 0.8
PHRASES = [
    "why did you use that method",
    "describe the data",
    "summary statistics",
    "run a full eda",
    "show the correlation matrix",
    "find outliers",
    "clean the dataset",
    "encode the categorical columns",
    "scale the numeric columns",
    "create features",
    "find clusters",
    "explain the best model",
    "show feature importance",
]
MAX_COLUMNS = 12  # per kind, so that the list stays short


def _normal(text: str) -> str:
    return re.sub(r"[\s_]+", " ", re.sub(r"[^\w\s]", "", text.lower())).strip()


def candidates(schema: dict) -> list[str]:
    numeric = [c["name"] for c in schema["columns"] if c["type"] == "numeric"][:MAX_COLUMNS]
    labelled = [c["name"] for c in schema["columns"] if c["type"] in ("categorical", "boolean")][
        :MAX_COLUMNS
    ]
    made = list(PHRASES)
    for name in numeric:
        made += [
            f"show the distribution of {name}",
            f"find outliers in {name}",
            f"what factors affect {name}",
        ]
    for name in numeric + labelled:
        made.append(f"predict {name}")
    for name in labelled:
        made += [f"show the categories of {name}", f"classify {name}"]
    made += [
        f"is there a significant difference in {n} between {g}"
        for n in numeric[:6]
        for g in labelled[:6]
    ]
    return made


def suggest(question: str, schema: dict) -> str | None:
    """The closest phrase Prism understands, or None if nothing is close or the question is already one."""
    text = _normal(question)
    by_text = {_normal(c): c for c in candidates(schema)}
    if not text or text in by_text:
        return None
    found = get_close_matches(text, list(by_text), n=1, cutoff=CUTOFF)
    return by_text[found[0]] if found else None
