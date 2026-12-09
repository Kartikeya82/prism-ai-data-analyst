"""Questions with one fixed meaning go straight to their tool, without a model call.

The whole question must match a pattern, and any column named must be one of the table's own
columns with the right type. Anything else (a filter, "by", "top", a follow-up) goes to the model.
"""

import re

NOUN = r"(?:this |the |my )?(?:dataset|data|file|table)"
ROUTES = [
    ("propose_cleaning_plan", rf"(?:please )?(?:clean|clean up|tidy)(?: up)? {NOUN}"),
    (
        "detect_issues",
        rf"(?:(?:check|show|find|detect) )?(?:me )?(?:the )?data (?:quality|issues|problems)"
        rf"(?: issues)?(?: (?:in|of|for) {NOUN})?"
        rf"|(?:check|scan) {NOUN} for (?:issues|problems|errors)"
        rf"|(?:(?:are|is) there |do (?:we |i |you )?have |show |find |check for |any )(?:any )?"
        rf"(?:missing|null|blank|empty) (?:values|data|cells|entries)(?: in {NOUN})?"
        rf"|(?:(?:are|is) there |do (?:we |i |you )?have |show |find |check for |any )(?:any )?duplicate(?:d)?(?: rows| records|s)?"
        rf"(?: in {NOUN})?",
    ),
    (
        "run_full_eda",
        rf"(?:(?:please )?(?:perform|run|do|give me|show me) )?(?:a |an )?(?:full |complete )?"
        rf"(?:eda|exploratory data analysis)(?: (?:on|of|for) {NOUN})?"
        # "generate a report", "make a full report on this data": the same report
        rf"|(?:please )?(?:generate|make|create|produce|build|write|give me|show me|i want|i need)(?: me)? "
        rf"(?:a |an )?(?:full |complete |detailed |data |eda |analysis )*report"
        rf"(?: (?:on|of|for|about) (?:this |the |my )?(?:{NOUN[len('(?:this |the |my )?'):]}|this))?",
    ),
    (
        "describe_dataset",
        rf"(?:describe|summari[sz]e) {NOUN}|(?:show )?(?:me )?(?:the )?summary statistics(?: (?:of|for) {NOUN})?",
    ),
    (
        "compute_correlation_matrix",
        r"(?:what|which) columns are (?:most |highly )?correlated|(?:show )?(?:the )?correlation matrix",
    ),
    (
        "detect_outliers",
        rf"(?:find |detect |show )?(?:me )?(?:any |the )?outliers(?: (?:in|of) {NOUN})?",
    ),
]
ONE_COLUMN = [
    ("analyse_distribution", r"(?:show me |what is )?(?:the )?distribution of (.+)", "numeric"),
    (
        "detect_outliers",
        r"(?:find |detect |show )?(?:me )?(?:any |the )?outliers in (.+)",
        "numeric",
    ),
    (
        "analyse_categorical",
        r"(?:show |give )?(?:me )?(?:the )?(?:value )?counts of (.+)",
        "categorical",
    ),
]
TWO_COLUMNS = r"(?:show |what is )?(?:the )?correlation (?:between|of) (.+?) and (.+)"
SCATTER = (
    r"(?:(?:show|make|draw|create|generate|plot)(?: me)? )?(?:a |an )?scatter ?(?:plot|chart|graph)? "
    r"(?:of|for) (.+?) (?:vs\.?|versus|against|and) (.+)"
)


def _column(text: str, schema: dict, kinds: tuple) -> str | None:
    wanted = re.sub(r"[\s_]+", " ", text.strip().lower())
    wanted = re.sub(r"^the ", "", wanted)
    # Exactly the column's name; failing that, with a plural taken off ("regions" for region).
    for option in (
        wanted,
        wanted[:-2] if wanted.endswith("es") else "",
        wanted[:-1] if wanted.endswith("s") else "",
    ):
        found = [
            c["name"]
            for c in schema["columns"]
            if option and re.sub(r"[\s_]+", " ", c["name"].lower()) == option and c["type"] in kinds
        ]
        if len(found) == 1:
            return found[0]
    return None


COLUMNS = r"(?:the |all |all the )?(?:categorical|text) (?:columns|variables|features)"
NUMBERS = r"(?:the |all |all the )?(?:numeric|numerical) (?:columns|variables|features)"
TRANSFORMS = [
    ("encode_categorical", rf"(?:please )?(?:encode|one[- ]hot encode) {COLUMNS}", {}),
    ("scale_numeric", rf"(?:please )?(?:scale|standardi[sz]e) {NUMBERS}", {"method": "standard"}),
    (
        "scale_numeric",
        rf"(?:please )?(?:(?:normali[sz]e|min[- ]max scale|rescale) {NUMBERS}"
        rf"|scale {NUMBERS} (?:with|using|by) min[- ]max)",
        {"method": "minmax"},
    ),
    (
        "create_features",
        r"(?:please )?(?:(?:create|add|engineer|generate) (?:the |some |new )*features|extract (?:the )?date (?:features|parts))",
        {},
    ),
]


GROUP_KINDS = ("categorical", "boolean")
COMPARE = [
    r"(?:is there (?:a |any )?(?:significant |statistically significant )?difference in (.+?) (?:between|across|by|among) (.+))",
    r"(?:(?:compare|test) (.+?) (?:between|across|by|among) (.+))",
    r"(?:does (.+?) differ (?:significantly )?(?:between|across|by|among) (.+))",
]
ASSOCIATED = r"is (.+?) (?:associated|related|dependent) (?:with|to|on) (.+)"


def _group(text: str, schema: dict) -> str | None:
    """A column to compare by: a categorical or yes/no column, or the name an encoding step split
    into yes/no columns (region for region_East, region_West, ...)."""
    if found := _column(text, schema, GROUP_KINDS):
        return found
    wanted = re.sub(r"^the ", "", re.sub(r"[\s_]+", " ", text.strip().lower()))
    options = {wanted, wanted.removesuffix("s"), wanted.removesuffix("es")} - {""}
    parts: dict[str, int] = {}
    for c in schema["columns"]:
        if c["type"] == "boolean" and "_" in c["name"]:
            prefix = c["name"].rsplit("_", 1)[0]
            parts[prefix] = parts.get(prefix, 0) + 1
    found = [p for p, n in parts.items() if n >= 2 and re.sub(r"[\s_]+", " ", p.lower()) in options]
    return found[0] if len(found) == 1 else None


def _hypothesis(text: str, schema: dict) -> tuple[str, dict] | None:
    for pattern in COMPARE:
        if match := re.fullmatch(pattern, text):
            value = _column(match[1], schema, ("numeric",))
            group = _group(match[2], schema)
            if value and group:
                return "run_hypothesis_test", {"value": value, "group": group}
    if match := re.fullmatch(ASSOCIATED, text):
        a, b = (_column(match[i], schema, GROUP_KINDS) for i in (1, 2))
        if a and b and a != b:
            return "run_hypothesis_test", {"a": a, "b": b}
    return None


REGRESSION = r"(?:what|which) (?:columns|variables|factors|features) (?:best )?(?:predict|explain|drive|affect|influence) (.+)"
EXPLICIT_REGRESSION = r"(?:please )?(?:run|fit|do) (?:a |an )?(linear|logistic) regression (?:of|for|on|predicting) (.+)"


def _regression(text: str, schema: dict) -> tuple[str, dict] | None:
    if match := re.fullmatch(REGRESSION, text):
        if target := _column(match[1], schema, ("numeric", "boolean", "categorical")):
            return "run_regression", {"target": target}
    if match := re.fullmatch(EXPLICIT_REGRESSION, text):
        kinds = ("numeric",) if match[1] == "linear" else ("boolean", "categorical")
        if target := _column(match[2], schema, kinds):
            return "run_regression", {"target": target}
    return None


PREDICT = r"(?:can you |please )?(predict|classify) (.+)"
MODELS = (
    r"(?:compare models (?:for|to predict|that predict) (.+)"
    r"|(?:which|what) model (?:best )?predicts (.+?)(?: best)?"
    r"|train (?:a |some )?models? to predict (.+))"
)
WHETHER = r"(?:can you |please )?predict whether (?:an? |the )?(.+)"


def _ml(text: str, schema: dict) -> tuple[str, dict] | None:
    kinds = ("numeric", "boolean", "categorical")
    if match := re.fullmatch(MODELS, text):
        if target := _column(next(g for g in match.groups() if g), schema, kinds):
            return "compare_models", {"target": target}
    if match := re.fullmatch(r"(?:can you |please )?predict (.+?) as a number", text):
        if target := _column(match[1], schema, ("numeric",)):
            return "compare_models", {"target": target, "task": "regression"}
    if match := re.fullmatch(PREDICT, text):
        if target := _column(match[2], schema, kinds):
            arguments = {"target": target}
            if match[1] == "classify":
                arguments["task"] = "classification"
            return "compare_models", arguments
    if match := re.fullmatch(WHETHER, text):
        words = match[1].split()
        for size in (1, 2, 3):  # the target is the last word or two: "an order will be returned"
            if len(words) >= size and (
                target := _column(" ".join(words[-size:]), schema, ("boolean", "categorical"))
            ):
                return "compare_models", {"target": target}
    return None


CLUSTER = (
    r"(?:please )?(?:(?:find|show|create|make|run|do|detect|identify) )?(?:me )?(?:the |some |any )?"
    r"(?:(?:customer |data |row )?(?:clusters?|segments?|groups?)(?: in (?:the |my |this )?(?:dataset|data|file|table))?"
    r"|(?:k[- ]means )?clustering(?: (?:on|of) (?:the |my |this )?(?:dataset|data|file|table))?)"
    r"|(?:cluster|segment) (?:the |my |this )?(?:dataset|data|file|table|rows|customers)"
)


def _transform(text: str, schema: dict) -> tuple[str, dict] | None:
    for tool, pattern, arguments in TRANSFORMS:
        if re.fullmatch(pattern, text):
            return tool, dict(arguments)
    if match := re.fullmatch(r"(one[- ]hot|label) encode (.+)", text):
        if column := _column(match[2], schema, ("categorical",)):
            return "encode_categorical", {
                "column": column,
                "method": "one_hot" if "hot" in match[1] else "label",
            }
    if match := re.fullmatch(r"(?:please )?log[- ]transform (.+)", text):
        if column := _column(match[1], schema, ("numeric",)):
            return "create_features", {"log": [column]}
    if match := re.fullmatch(r"(?:please )?(?:polynomial|squared) features (?:of|for) (.+)", text):
        if column := _column(match[1], schema, ("numeric",)):
            return "create_features", {"polynomial": [column]}
    if match := re.fullmatch(
        r"(?:please )?(?:the )?interaction (?:between|of) (.+?) and (.+)", text
    ):
        a, b = (_column(match[i], schema, ("numeric",)) for i in (1, 2))
        if a and b and a != b:
            return "create_features", {"interaction": [a, b]}
    return None


FORECAST = (
    r"\bforecast\w*|\bpredict\w*\b.*\b(next|future|coming|upcoming)\b"
    r"|\b(what|how \w+) will\b|\bnext (\d+ )?(week|month|quarter|year)s?\b"
    r"|\b(for|in|over) the (next|coming|upcoming)\b"
)
TIME_QUESTIONS = [
    ("test_stationarity", r"\bstationar\w*"),
    ("test_autocorrelation", r"\bauto[- ]?correlat\w*|\bljung\b"),
    (
        "test_trend",
        r"\b(is there|does|do|test|check|any|significant)\b.*\btrend|\btrending (up|down)"
        r"|\bmann[- ]kendall\b|^(show |what is )?(me )?(the )?trend (of|in|for)\b",
    ),
    ("detect_time_series", r"\btime series\b"),
    ("forecast_values", FORECAST),
]
MEASURES = re.compile(r"revenue|sales|amount|total|value", re.IGNORECASE)


def _named(text: str, name: str) -> bool:
    words = re.escape(re.sub(r"[\s_]+", " ", name.lower()))
    return bool(re.search(rf"(?<!\w){words}(s|es)?(?!\w)", text))


def time_series(question: str, schema: dict) -> tuple[str, dict] | str | None:
    """A forecasting or time series question: the tool and its columns, or a sentence saying what
    is missing. None for any other question. Never a model's choice: running the nearest thing
    instead would look like an answer."""
    text = re.sub(r"[\s_]+", " ", question.strip().lower()).rstrip("?.! ")
    tool = next((name for name, pattern in TIME_QUESTIONS if re.search(pattern, text)), None)
    if tool is None:
        return None
    kinds: dict[str, list[str]] = {}
    for column in schema["columns"]:
        kinds.setdefault(column["type"], []).append(column["name"])
    dates, numbers = kinds.get("datetime", []), kinds.get("numeric", [])
    named = [name for name in numbers if _named(text, name)]
    # "forecast" as a word in a question about a column of that name is not a request.
    if tool == "forecast_values" and any(
        re.search(FORECAST, re.sub(r"[\s_]+", " ", c["name"].lower())) for c in schema["columns"]
    ):
        if not re.search(r"\bnext\b|\bwill\b|\bcoming\b|\bfuture\b", text):
            return None
    if not dates:
        return "This needs a column of dates, and this table has none."
    chosen = [name for name in dates if _named(text, name)]
    if len(dates) > 1 and len(chosen) != 1:
        return f"Name the date column to use: {', '.join(dates)}."
    groups = [name for name in kinds.get("categorical", []) if _named(text, name)]
    if groups:
        return (
            f"Prism looks at one series over all rows; it cannot split it by {groups[0]}. "
            "Ask without it."
        )
    if len(named) != 1:
        likely = [name for name in numbers if MEASURES.search(name)]
        named = numbers if len(numbers) == 1 else likely if len(likely) == 1 else named
    if len(named) != 1:
        if not numbers:
            return "This needs a numeric column, and this table has none."
        return f"Name one column to look at over time: {', '.join(numbers)}."
    return tool, {"value_col": named[0], "date_col": (chosen or dates)[0]}


def route(question: str, schema: dict) -> tuple[str, dict] | None:
    text = re.sub(r"\s+", " ", question.strip().lower()).rstrip("?.! ")
    if isinstance(found := time_series(question, schema), tuple):
        return found
    if (
        found := _transform(text, schema)
        or _hypothesis(text, schema)
        or _regression(text, schema)
        or _ml(text, schema)
    ):
        return found
    if re.fullmatch(CLUSTER, text):
        return "cluster_data", {}
    for tool, pattern in ROUTES:
        if re.fullmatch(pattern, text):
            return tool, {}
    for tool, pattern, kind in ONE_COLUMN:
        match = re.fullmatch(pattern, text)
        kinds = ("categorical", "boolean") if kind == "categorical" else (kind,)
        if match and (column := _column(match[1], schema, kinds)):
            return tool, {
                "column" if tool != "detect_outliers" else "columns": (
                    column if tool != "detect_outliers" else [column]
                )
            }
    if match := re.fullmatch(TWO_COLUMNS, text) or re.fullmatch(SCATTER, text):
        x, y = (_column(match[i], schema, ("numeric",)) for i in (1, 2))
        if x and y and x != y:
            return "compute_correlation", {"x": x, "y": y}
    return None
