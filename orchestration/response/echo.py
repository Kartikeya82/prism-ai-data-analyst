"""Warns when a column the user named is not in what the model chose to run: asked about revenue,
answered with quantity. By rule, with no model call. It only looks at column names."""

import re

from orchestration.validation.sql_recount import parse

# Column names that are also everyday words: naming one says little about wanting that column.
COMMON = set(
    "id name date time type value count total number year month day week index key code data "
    "level rank".split()
)
LEAVE_OUT = re.compile(
    r"\b(not|without|except|excluding|instead|other than|rather than|ignor\w*|apart from)\b"
)
# These use every other column unless told which.
ALL_UNLESS_TOLD = (
    "run_regression",
    "compare_models",
    "train_classifier",
    "train_regressor",
    "explain_model",
)


def _plain(text: str) -> str:
    return re.sub(r"[\s_]+", " ", text.lower())


def _named(question: str, columns: list[str]) -> list[str]:
    text, found = _plain(question), []
    # Longest first, so that "unit price" is not also read as "price".
    for column in sorted(columns, key=len, reverse=True):
        name = _plain(column)
        if len(name) < 3 or name in COMMON:
            continue
        plural = re.escape(name[:-1]) + "ies" if name.endswith("y") else re.escape(name) + "e?s"
        pattern = rf"(?<!\w)(?:{re.escape(name)}|{plural})(?!\w)"
        if re.search(pattern, text):
            found.append(column)
            text = re.sub(pattern, " | ", text)
    return found


def _walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def warning(
    question: str, columns: list[str], tool: str, arguments: dict, planned_by: str
) -> str | None:
    if planned_by != "model" or LEAVE_OUT.search(question.lower()):
        return None  # a rule takes its columns from the question itself
    named = _named(question, columns)
    if not named:
        return None
    if tool == "run_sql_query":
        tree = parse(arguments["query"])
        if tree is None or any(n.get("class") == "STAR" for n in _walk(tree)):
            return None
        used = [n["column_names"][-1] for n in _walk(tree) if n.get("class") == "COLUMN_REF"]
        counts_rows = any(n.get("function_name") == "count_star" for n in _walk(tree))
        if counts_rows and re.search(r"\b(how many|number of|count)\b", question.lower()):
            return None
    else:
        if tool in ALL_UNLESS_TOLD and not arguments.get("features"):
            return None
        given = [v for a in arguments.values() for v in (a if isinstance(a, list) else [a])]
        used = [v for v in given if v in columns]
    if not used:
        return None
    lower = {u.lower() for u in used}
    missing = [c for c in named if c.lower() not in lower]
    if not missing:
        return None
    known = {c.lower(): c for c in columns}
    ran = list(dict.fromkeys(known[u.lower()] for u in used if u.lower() in known))
    return (
        f"You mentioned {', '.join(missing)}, but this answer does not use "
        f"{'it' if len(missing) == 1 else 'them'}. It used {', '.join(ran) or 'other figures'}. "
        "Check that it answers your question."
    )
