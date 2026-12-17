"""The expected answers for the linked-tables benchmark, worked out with pandas alone (no SQL, no Studio
code), so that they can be set against what Studio says."""

import pandas as pd


def duplicate_keys(frame: pd.DataFrame, column: str) -> dict[str, int]:
    """{key: rows} for every key that is on more than one row."""
    counts = frame[column].dropna().astype(str).value_counts()
    return {key: int(n) for key, n in counts[counts > 1].items()}


def _keys(frame: pd.DataFrame, column: str) -> pd.Series:
    return frame[column].astype("string")


def orphans(main: pd.DataFrame, lookup: pd.DataFrame, main_key: str, lookup_key: str) -> dict:
    """What a left join of `main` to `lookup` leaves without a match."""
    known = set(_keys(lookup, lookup_key).dropna())
    keys = _keys(main, main_key)
    missing = keys.isna()
    matched = keys.isin(known) & ~missing
    unmatched = ~matched & ~missing
    return {
        "total": len(main),
        "matched": int(matched.sum()),
        "unknown": int((~matched).sum()),
        "missing_key": int(missing.sum()),
        "unmatched_key_rows": int(unmatched.sum()),
        "orphan_keys": sorted(keys[unmatched].unique()),
        "rows_per_orphan_key": {k: int(n) for k, n in keys[unmatched].value_counts().items()},
    }


def totals(
    main: pd.DataFrame, lookup: pd.DataFrame, main_key: str, lookup_key: str, measure: str
) -> dict:
    """The sum of `measure`, split into rows that match a lookup row and rows that show as Unknown."""
    keys = _keys(main, main_key)
    matched = keys.isin(set(_keys(lookup, lookup_key).dropna())) & keys.notna()
    return {
        "total": float(main[measure].sum()),
        "matched": float(main.loc[matched, measure].sum()),
        "unknown": float(main.loc[~matched, measure].sum()),
    }
