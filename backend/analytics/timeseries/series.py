"""Turns two columns into a series with one value per period. Rule-based.

Files such as order lists have many rows per date: their values are added up (or averaged) per
period. Nothing is filled in: a missing period is reported, not invented.
"""

import pandas as pd

from backend.data.schema import column_type

# frequency code -> (word, season length in periods, length in days)
FREQUENCIES = {
    "h": ("hour", 24, 1 / 24),
    "D": ("day", 7, 1),
    "W": ("week", 52, 7),
    "M": ("month", 12, 30.44),
    "Q": ("quarter", 4, 91.31),
    "Y": ("year", None, 365.25),
}
ORDER = list(FREQUENCIES)
MIN_POINTS = 8
MAX_POINTS = 5000


def frequency_of(dates: pd.Series) -> str:
    """From the typical gap between the distinct dates."""
    days = dates.drop_duplicates().sort_values().diff().dropna().median() / pd.Timedelta("1D")
    for code, limit in [("h", 0.5), ("D", 1.5), ("W", 10), ("M", 45), ("Q", 135)]:
        if days <= limit:
            return code
    return "Y"


def prepare_series(
    frame: pd.DataFrame,
    date_col: str,
    value_col: str,
    frequency: str | None = None,
    how: str = "sum",
) -> tuple[pd.Series, dict]:
    """The series, indexed by period, and what was done to make it. `info["reason"]` says why it
    cannot be used; the series is then whatever there was."""
    for name in (date_col, value_col):
        if name not in frame.columns:
            raise ValueError(f"There is no column named {name}.")
    if column_type(frame[date_col]) != "datetime":
        raise ValueError(f"{date_col} is not a date column.")
    if column_type(frame[value_col]) != "numeric":
        raise ValueError(f"{value_col} is not a numeric column.")
    data = frame[[date_col, value_col]].dropna()
    dates = data[date_col]
    if dates.nunique() < 2:
        raise ValueError("A time series needs at least two different dates.")

    found = frequency_of(dates)
    repeated = bool(dates.dt.to_period(found).duplicated().any())
    span = (dates.max() - dates.min()) / pd.Timedelta("1D")
    code = found
    if frequency:
        if ORDER.index(frequency) < ORDER.index(found):
            raise ValueError(
                f"The data is by {FREQUENCIES[found][0]}; it cannot be split by "
                f"{FREQUENCIES[frequency][0]}."
            )
        code = frequency
    elif repeated:
        # Many rows per period: the longest period that still leaves enough points.
        coarse = "M" if span >= 730 else "W" if span >= 168 else "D" if span >= 14 else found
        code = max(found, coarse, key=ORDER.index)

    periods = dates.dt.to_period(code)
    aggregated = bool(periods.duplicated().any())
    series = data[value_col].astype(float).groupby(periods).agg(how).sort_index()

    left_out = []
    if aggregated and len(series) > 2:
        # A first or last period the data only partly covers would look like a rise or a fall.
        gap = dates.drop_duplicates().sort_values().diff().dropna().median()
        slack = max(gap, pd.Timedelta(days=0.1 * FREQUENCIES[code][2])) + pd.Timedelta("1D")
        if dates.min() - series.index[0].start_time > slack:
            left_out.append(str(series.index[0]))
            series = series.iloc[1:]
        if series.index[-1].end_time - dates.max() > slack:
            left_out.append(str(series.index[-1]))
            series = series.iloc[:-1]

    missing = pd.period_range(series.index[0], series.index[-1], freq=code).difference(series.index)
    word, season, _ = FREQUENCIES[code]
    reason = None
    if len(missing):
        shown = ", ".join(str(p) for p in missing[:5])
        reason = (
            f"{len(missing)} {word}s have no data ({shown}{', ...' if len(missing) > 5 else ''}). "
            "Nothing is filled in. Ask by a longer period, for example by month."
        )
    elif len(series) < MIN_POINTS:
        reason = f"There are only {len(series)} {word}s of data; at least {MIN_POINTS} are needed."
    elif len(series) > MAX_POINTS:
        reason = (
            f"There are {len(series):,} {word}s, more than {MAX_POINTS:,}. Ask by a longer period."
        )
    elif series.nunique() < 2:
        reason = f"{value_col} is the same in every {word}."
    info = {
        "date_column": date_col,
        "value_column": value_col,
        "frequency": word,
        "code": code,
        "season_length": season,
        "n_periods": len(series),
        "start": str(series.index[0]),
        "end": str(series.index[-1]),
        "aggregated": aggregated,
        "how": how,
        "rows_used": len(data),
        "rows_missing": len(frame) - len(data),
        "gap_count": len(missing),
        "gaps": [str(p) for p in missing[:10]],
        "partial_left_out": left_out,
        "valid": reason is None,
        "reason": reason,
    }
    return series, info


def label(period: pd.Period) -> str:
    start = period.start_time
    return start.isoformat(sep=" ") if period.freqstr.lower() == "h" else start.date().isoformat()
