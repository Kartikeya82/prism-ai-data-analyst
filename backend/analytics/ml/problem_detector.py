"""What kind of problem a target column poses. Rules only: a model never decides it."""

import pandas as pd

from backend.data.schema import column_type

MAX_CLASSES = 10
Problem = str  # "binary", "multiclass" or "regression"


def detect(frame: pd.DataFrame, target: str, task: str | None = None) -> Problem:
    """binary (2 values), multiclass (3 to 10) or regression (a number). `task` is what the user
    said: "classification" or "regression". A number with 3 to 10 whole values could be either, so
    it is not guessed."""
    if target not in frame.columns:
        raise ValueError(f"There is no column named '{target}'.")
    column = frame[target].dropna()
    kind, values = column_type(frame[target]), column.nunique()
    if kind == "datetime":
        raise ValueError(
            f"'{target}' is a date column; there is nothing to predict from it directly."
        )
    if values < 2:
        raise ValueError(f"'{target}' has {values} distinct value; there is nothing to predict.")
    if kind == "numeric" and values > 2:
        whole = bool((column % 1 == 0).all())
        if task == "regression" or (task is None and not (whole and values <= MAX_CLASSES)):
            return "regression"
        if task is None:
            raise ValueError(
                f"'{target}' holds whole numbers with {values} values, so it could be a category or a "
                f"quantity. Ask again as 'classify {target}' or 'predict {target} as a number'."
            )
    elif task == "regression":
        raise ValueError(f"'{target}' is not a number, so it cannot be predicted as one.")
    if values > MAX_CLASSES:
        raise ValueError(
            f"'{target}' has {values} classes; at most {MAX_CLASSES} are supported. Group the rare ones first."
        )
    return "binary" if values == 2 else "multiclass"
