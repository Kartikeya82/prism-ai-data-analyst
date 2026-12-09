""" "What this means" for each section of the full report, written by rule from the section's own checked
figures. Plain wording that describes what is in the data; it never says why (no causes, no advice).
Every number is one the section states (or a count of them)."""

from orchestration.response.findings import _list, _number

SKEW_LIMIT = 0.5  # |skewness| above this is called skewed; above 1, strongly
SHARE = 50.0  # a value holding more than this percent of a column dominates it
STRONG, MODERATE = 0.7, 0.4  # |r| bands


def quality(report: dict) -> str:
    q, rows = report["quality"], report["schema"]["row_count"]
    problems = []
    if q["duplicate_rows"]:
        problems.append(
            f"{q['duplicate_rows']:,} of {rows:,} rows repeat an earlier row, so totals and counts "
            "may count the same record twice"
        )
    if q["high_null"]:
        problems.append(f"over half of {_list(q['high_null'])} is missing")
    if q["constant"]:
        problems.append(
            f"{_list(q['constant'])} holds a single value, so it cannot tell rows apart"
        )
    if q["high_cardinality"]:
        problems.append(f"{_list(q['high_cardinality'])} has more than 50 distinct values")
    if not problems:
        return "No repeated rows, no mostly-empty column and no single-value column: the table can be analysed as it is."
    return "Worth looking at before relying on the rest: " + "; ".join(problems) + "."


def describe(report: dict) -> str:
    columns = report["describe"]["columns"]
    numeric = {
        n: c for n, c in columns.items() if c["mean"] is not None and c["median"] is not None
    }
    gaps = {n: c["null_count"] for n, c in columns.items() if c["null_count"]}
    text = f"{len(numeric)} of {len(columns)} columns are numbers."
    wide = [
        n for n, c in numeric.items()
        if c["std"] is not None and c["mean"] and abs(c["std"]) > abs(c["mean"])
    ]  # fmt: skip
    if wide:
        text += f" In {_list(wide)} the values vary by more than their average, so the average alone is a poor summary."
    if gaps:
        most = max(gaps, key=gaps.get)
        many = len(gaps) > 1
        text += f" {len(gaps)} column{'s' if many else ''} {'have' if many else 'has'} gaps; most in {most} ({gaps[most]:,} missing)."
    return text


def outliers(report: dict) -> str:
    found = {n: c for n, c in report["outliers"]["columns"].items() if c["outlier_count"]}
    total = len(report["outliers"]["columns"])
    if not found:
        return f"No value in the {total} numeric columns lies far from the rest."
    most = max(found, key=lambda n: found[n]["outlier_count"])
    share = 100 * found[most]["outlier_count"] / report["schema"]["row_count"]
    return (
        f"Outliers are values far from most of the others. They are not necessarily mistakes: they may "
        f"be real large or small cases. {found[most]['outlier_count']:,} in {most} ({share:.1f}% of rows) "
        f"is the most; {len(found)} of {total} numeric columns have some."
    )


def correlation(report: dict) -> str:
    pairs = [p for p in report["correlation"]["pairs"] if p["r"] is not None]
    if not pairs:
        return "No pair of numeric columns had enough spread to compare."
    top = pairs[0]
    size = abs(top["r"])
    band = "strongly" if size >= STRONG else "moderately" if size >= MODERATE else "only weakly"
    way = "rise and fall together" if top["r"] > 0 else "move in opposite directions"
    strong = sum(1 for p in pairs if abs(p["r"]) >= STRONG)
    return (
        f"{top['x']} and {top['y']} are {band} related: they tend to {way} (r = {top['r']:.2f}). "
        f"{strong} of {len(pairs)} pairs {'is' if strong == 1 else 'are'} strongly related. Related is not the same as one causing the other."
    )


def distributions(report: dict) -> str:
    skewed = [
        d
        for d in report["distributions"]
        if d["skewness"] is not None and abs(d["skewness"]) > SKEW_LIMIT
    ]
    names = lambda direction: [
        d["column"] for d in skewed if (d["skewness"] > 0) == direction
    ]  # noqa: E731
    parts = []
    if names(True):
        parts.append(
            f"a long tail of unusually large values in {_list(names(True))}, so most values sit below the average"
        )
    if names(False):
        parts.append(
            f"a long tail of unusually small values in {_list(names(False))}, so most values sit above the average"
        )
    if not parts:
        return f"The {len(report['distributions'])} numeric columns shown are roughly symmetric: values spread evenly around the middle."
    return "; ".join(parts)[0].upper() + "; ".join(parts)[1:] + "."


def categorical(report: dict) -> str:
    dominated = []
    for item in report["categorical"]:
        top = item["values"][0] if item["values"] else None
        if top and top["percent"] > SHARE:
            dominated.append(f"{item['column']} ({top['value']}, {top['percent']:.1f}%)")
    if dominated:
        return f"One value makes up over half of {_list(dominated, 4)}, so these columns say little about differences between rows."
    widest = max(report["categorical"], key=lambda i: i["cardinality"])
    return (
        f"No single value dominates the {len(report['categorical'])} columns shown; "
        f"{widest['column']} has the most variety ({_number(widest['cardinality'])} distinct values)."
    )
