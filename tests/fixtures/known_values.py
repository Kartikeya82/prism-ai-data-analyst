"""Small DataFrames whose statistics are known in advance."""

import numpy as np
import pandas as pd


def known_means() -> pd.DataFrame:
    """Means: a = 3.0, b = 25.0."""
    return pd.DataFrame({"a": [1, 2, 3, 4, 5], "b": [10, 20, 30, 40, 25]})


def known_pearson() -> pd.DataFrame:
    """Normally distributed x and y with Pearson r = 0.75 by construction."""
    rng = np.random.default_rng(0)
    x, noise = rng.standard_normal((2, 200))
    x = (x - x.mean()) / x.std()
    noise = noise - noise.mean()
    noise -= x * (noise @ x) / (x @ x)  # make the noise uncorrelated with x
    noise /= noise.std()
    return pd.DataFrame({"x": x, "y": 0.75 * x + np.sqrt(1 - 0.75**2) * noise})


def known_distribution() -> pd.DataFrame:
    """Classes: a = 50%, b = 30%, c = 20%."""
    return pd.DataFrame({"label": ["a"] * 5 + ["b"] * 3 + ["c"] * 2})


def known_outliers() -> pd.DataFrame:
    """One outlier by either method: 1000, at row 20. The empty first row still counts."""
    return pd.DataFrame({"x": [np.nan, *range(1, 20), 1000]})


def known_skewed() -> pd.DataFrame:
    """y rises with x but is strongly skewed, so Spearman is exactly 1 and Pearson is not."""
    x = np.arange(1.0, 201.0)
    return pd.DataFrame({"x": x, "y": np.exp(x / 20)})
