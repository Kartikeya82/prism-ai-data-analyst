"""From the issues found to the steps proposed, by fixed rules, each with a one-line reason."""

ORDER = {
    "drop_column": 0,
    "cast_numeric": 1,
    "cast_datetime": 1,
    "drop_duplicates": 2,
    "impute_median": 3,
    "impute_mode": 3,
}


def _value(value) -> str:
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def citation(kind: str, column: str | None, p: dict) -> str:
    """The reason for one step, from its figures. Used when proposing and again when applying."""
    if kind == "drop_duplicates":
        return (
            f"Removed {p['rows']:,} duplicate rows (identical to an earlier row in every column); "
            f"{p['remaining']:,} rows remain."
        )
    if kind == "drop_column":
        return f"Dropped {column} because {p['null_percent']:.1f}% of its values are missing (over 50%)."
    if kind in ("cast_numeric", "cast_datetime"):
        noun = "numbers" if kind == "cast_numeric" else "dates"
        shown = ", ".join(repr(e) for e in p["examples"])
        return (
            f"Converted {column} to {noun} because {p['parsed_percent']:.1f}% of its values are "
            f"{noun}; {p['unparsed']:,} that were not ({shown}) became missing."
        )
    if kind == "impute_median":
        return (
            f"Imputed {p['missing']:,} missing values in {column} with the median "
            f"({_value(p['value'])}) because the column is numeric; the median is not pulled by outliers."
        )
    return (
        f"Imputed {p['missing']:,} missing values in {column} with the most frequent value "
        f"({_value(p['value'])}, {p['count']:,} rows) because the column is categorical."
    )


def plan(issues: dict) -> tuple[list[dict], list[str]]:
    """The steps in the order they run, and the problems that are only reported."""
    rows, wanted, flagged = issues["row_count"], [], []
    if issues["duplicate_rows"]:
        n = issues["duplicate_rows"]
        wanted.append(("drop_duplicates", None, {"rows": n, "remaining": rows - n}, True))
    for c in issues["columns"]:
        name, nulls = c["column"], c["null_count"]
        if c["high_null"]:
            wanted.append(("drop_column", name, {"null_percent": c["null_percent"]}, False))
        elif c["suggested_type"]:
            bad = c["unparsed_count"]
            present = rows - nulls
            parameters = {
                "parsed_percent": 100 * (present - bad) / present,
                "unparsed": bad,
                "examples": c["examples"],
            }
            wanted.append((f"cast_{c['suggested_type']}", name, parameters, True))
        elif nulls and c["type"] == "datetime":
            flagged.append(
                f"{name}: {nulls:,} missing dates are left as they are; no value would be a sound fill."
            )
        elif nulls and c["fill"]:
            median = c["type"] == "numeric"
            kind = "impute_median" if median else "impute_mode"
            parameters = {
                "missing": nulls,
                "value": c["fill"]["value"],
                "count": c["fill"]["count"],
            }
            wanted.append((kind, name, parameters, True))
    wanted.sort(key=lambda item: ORDER[item[0]])
    steps = [
        {
            "id": f"s{i}",
            "kind": kind,
            "column": column,
            "parameters": parameters,
            "citation": citation(kind, column, parameters),
            "default_on": default_on,
        }
        for i, (kind, column, parameters, default_on) in enumerate(wanted, 1)
    ]
    return steps, flagged
