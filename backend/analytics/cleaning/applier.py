"""Carrying out approved steps. numpy and plain Python compute; the verifier replays them in pandas."""

import numpy as np
import pandas as pd

from backend.analytics.cleaning.detector import duplicate_mask, parse_dates, parse_numbers
from backend.analytics.cleaning.planner import ORDER, citation


def apply_cleaning_plan(frame: pd.DataFrame, steps: list[dict]) -> tuple[pd.DataFrame, list[dict]]:
    """The table after the steps, and each step as applied, with its figures taken from the data
    as it stood at that point. Steps run in a fixed order whatever order they are given in."""
    frame = frame.copy()
    applied = []
    for step in sorted(steps, key=lambda s: ORDER[s["kind"]]):
        kind, column, before = step["kind"], step["column"], len(frame)
        if column is not None and column not in frame.columns:
            raise ValueError(f"The column {column} is not in the table.")
        if kind == "drop_duplicates":
            mask = np.array(duplicate_mask(frame), dtype=bool)
            frame = frame[~mask].reset_index(drop=True)
            parameters = {"rows": int(mask.sum()), "remaining": len(frame)}
        elif kind == "drop_column":
            parameters = {"null_percent": 100 * float(frame[column].isna().mean())}
            frame = frame.drop(columns=column)
        elif kind in ("cast_numeric", "cast_datetime"):
            parse = parse_numbers if kind == "cast_numeric" else parse_dates
            converted = parse(frame[column])
            present = frame[column].map(lambda v: not pd.isna(v) and str(v).strip() != "")
            bad = present & converted.isna()
            parameters = {
                "parsed_percent": 100 * (present.sum() - bad.sum()) / max(present.sum(), 1),
                "unparsed": int(bad.sum()),
                "examples": frame.loc[bad, column].astype(str).str.strip().unique()[:3].tolist(),
            }
            frame[column] = converted
        elif kind == "impute_median":
            values = parse_numbers(frame[column])
            known = values.dropna().to_numpy(float)
            if not len(known):
                raise ValueError(f"{column} has no values to take a median of.")
            middle = float(np.median(known))
            parameters = {"missing": int(values.isna().sum()), "value": middle, "count": 0}
            frame[column] = values.fillna(middle)
        else:
            present = frame[column].dropna().tolist()
            if not present:
                raise ValueError(f"{column} has no values to take the most frequent of.")
            counts: dict = {}
            for value in present:
                counts[value] = counts.get(value, 0) + 1
            top = min(counts, key=lambda v: (-counts[v], str(v)))
            parameters = {
                "missing": int(frame[column].isna().sum()),
                "value": top,
                "count": counts[top],
            }
            frame[column] = frame[column].fillna(top)
        applied.append(
            {
                **step,
                "parameters": parameters,
                "citation": citation(kind, column, parameters),
                "rows_before": before,
                "rows_after": len(frame),
            }
        )
    return frame, applied
