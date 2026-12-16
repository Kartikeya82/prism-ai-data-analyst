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


GRAPH_WORDS = re.compile(r"\b(graph|chart|plot|visuali[sz]e|visuali[sz]ation)\b")
BARE_GRAPH = re.compile(
    r"(?:please )?(?:(?:generate|make|draw|create|show|plot|give|build)(?: me)? )?(?:a |an |the |some )?"
    r"(?:(?:bar|line|pie|column|area|scatter|box) ?)?(?:graph|chart|plot|diagram|visuali[sz]ation)s?"
)


def is_bare_graph(question: str) -> bool:
    """The whole question is a request to draw a chart, naming nothing to draw."""
    return bool(BARE_GRAPH.fullmatch(re.sub(r"\s+", " ", question.strip().lower()).rstrip("?.! ")))


AMOUNT_WORDS = ("revenue", "sales", "amount", "profit", "total", "cost", "price")  # in this order


def graph_suggestion(question: str, schema: dict) -> str | None:
    """For a request to draw something without saying what: a total over time if the data has dates,
    else a total by label. The numeric column is the first one named like an amount."""
    if not GRAPH_WORDS.search(question.lower()):
        return None
    columns = schema["columns"]
    numeric = [c["name"] for c in columns if c["type"] == "numeric"]
    if not numeric:
        return None
    amount = next(
        (n for word in AMOUNT_WORDS for n in numeric if word in n.lower()),
        numeric[0],
    )
    by = next((c["name"] for c in columns if c["type"] == "datetime"), None) or next(
        (c["name"] for c in columns if c["type"] == "categorical"), None
    )
    return f"show total {amount} by {by}" if by else None


def examples(schema: dict) -> str:
    """Two or three questions that would work on this file."""
    numeric = [c["name"] for c in schema["columns"] if c["type"] == "numeric"]
    by = graph_suggestion("graph", schema)
    made = [f"“{by}”"] if by else []
    if numeric:
        made.append(f"“find outliers in {numeric[0]}”")
    made.append("“run a full eda”")
    return ", ".join(made)


def graph_question(question: str, schema: dict) -> str | None:
    """For a graph request Prism cannot read: what it needs to be told, with the column names."""
    if not GRAPH_WORDS.search(question.lower()):
        return None
    columns = schema["columns"]

    def names(*kinds: str) -> str:
        return ", ".join([c["name"] for c in columns if c["type"] in kinds][:MAX_COLUMNS])

    return (
        "Which columns should the graph use? Pick one number"
        f" ({names('numeric')}) and what to show it by"
        f" ({names('datetime', 'categorical', 'boolean')})."
    )


def suggest(question: str, schema: dict) -> str | None:
    """The closest phrase Prism understands, or None if nothing is close or the question is already one."""
    if graphed := graph_suggestion(question, schema):
        return graphed
    text = _normal(question)
    by_text = {_normal(c): c for c in candidates(schema)}
    if not text or text in by_text:
        return None
    found = get_close_matches(text, list(by_text), n=1, cutoff=CUTOFF)
    return by_text[found[0]] if found else None
