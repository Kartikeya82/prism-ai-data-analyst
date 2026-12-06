"""K-means clustering by rule. The columns are the numeric ones that can carry a grouping, standardised
so that no column dominates by its units; k is the one from 2 to 8 with the highest silhouette score
(the smaller k on a tie). Every seed is 42, so a run can be repeated. Nothing is filled in: rows with
a gap are dropped and counted."""

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

from backend.analytics.cleaning.transforms import _identifier_like
from backend.analytics.ml import features as feat
from backend.data.schema import column_type

SEED = 42
MAX_ROWS = 3000  # silhouette needs every pairwise distance
MIN_ROWS = 30
K_RANGE = range(2, 9)
STRONG, REASONABLE = (
    0.7,
    0.5,
)  # Kaufman and Rousseeuw: below 0.5 the structure is weak or artificial


def pick_columns(frame: pd.DataFrame, wanted: list[str] | None) -> tuple[list[str], list[dict]]:
    """The numeric columns to cluster on, and the ones left out with the reason."""
    names = wanted or list(frame.columns)
    for name in names:
        if name not in frame.columns:
            raise ValueError(f"There is no column named '{name}'.")
    chosen, excluded = [], []
    for name in dict.fromkeys(names):
        present = frame[name].dropna()
        if column_type(frame[name]) != "numeric":
            reason = "not a number column"
        elif present.nunique() < 2:
            reason = "it has one value or none"
        elif _identifier_like(name, present.to_numpy(dtype=float)):
            reason = "it looks like an identifier"
        else:
            chosen.append(name)
            continue
        if wanted:  # a column the user named is explained; the rest are not listed one by one
            excluded.append({"column": name, "reason": reason})
    if len(chosen) < 2:
        raise ValueError("Clustering needs at least two numeric columns that vary.")
    return chosen, excluded


def prepare(frame: pd.DataFrame, wanted: list[str] | None) -> dict:
    columns, excluded = pick_columns(frame, wanted)
    rows = frame[columns].dropna().astype(float)
    n_dropped = len(frame) - len(rows)
    if len(rows) < MIN_ROWS:
        raise ValueError(f"{len(rows)} rows with no gaps are too few to cluster (need {MIN_ROWS}).")
    n_rows, sampled = len(rows), len(rows) > MAX_ROWS
    if sampled:
        keep = np.sort(np.random.default_rng(SEED).choice(len(rows), MAX_ROWS, replace=False))
        rows = rows.iloc[keep]
    spread = rows.std(ddof=0)
    for name in spread.index[spread == 0]:
        columns.remove(name)
        excluded.append({"column": name, "reason": "it has one value among the rows used"})
    rows = rows[columns]
    if len(columns) < 2:
        raise ValueError("Clustering needs at least two numeric columns that vary.")
    return {
        "columns": columns,
        "excluded": excluded,
        "rows": rows,
        "Z": ((rows - rows.mean()) / rows.std(ddof=0)).to_numpy(),
        "n_rows": n_rows,
        "n_used": len(rows),
        "sampled": sampled,
        "n_dropped": n_dropped,
        "dropped_rows_warning": feat.dropped_warning(n_dropped, len(frame)),
    }


def fit(Z: np.ndarray, k: int) -> KMeans:
    return KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(Z)


def inertia(Z: np.ndarray, labels: np.ndarray, k: int) -> float:
    """Squared distance of each row to the mean of its cluster. Worked out from the final labels, not
    taken from KMeans, whose own figure belongs to its last centres one step earlier."""
    counts = np.bincount(labels, minlength=k)[:, None]
    centres = (
        np.stack([np.bincount(labels, Z[:, j], k) for j in range(Z.shape[1])], axis=1) / counts
    )
    return float(((Z - centres[labels]) ** 2).sum())


def by_size(labels: np.ndarray, k: int) -> np.ndarray:
    """Cluster numbers re-assigned so that cluster 0 is the largest (ties by the old number)."""
    order = np.argsort(-np.bincount(labels, minlength=k), kind="stable")
    new = np.empty(k, dtype=int)
    new[order] = np.arange(k)
    return new[labels]


def quality(score: float) -> str:
    return "strong" if score >= STRONG else "reasonable" if score >= REASONABLE else "weak"


def pca(Z: np.ndarray) -> tuple[np.ndarray, list[float]]:
    """The first two principal components of the standardised table, and the share of variance each holds."""
    centred = Z - Z.mean(axis=0)
    U, S, _ = np.linalg.svd(centred, full_matrices=False)
    share = S**2 / (S**2).sum()
    return (U[:, :2] * S[:2]), [float(share[0]), float(share[1])]


def cluster(prepared: dict) -> dict:
    Z, rows = prepared["Z"], prepared["rows"]
    scores, fits = [], {}
    for k in K_RANGE:
        if k >= len(Z):
            break
        model = fit(Z, k)
        fits[k] = model
        scores.append(
            {
                "k": k,
                "silhouette": float(silhouette_score(Z, model.labels_)),
                "inertia": inertia(Z, model.labels_, k),
            }
        )
    best = max(scores, key=lambda s: (s["silhouette"], -s["k"]))
    k = best["k"]
    labels = by_size(fits[k].labels_, k)
    overall, spread = rows.mean(), rows.std(ddof=0)
    profiles = []
    for c in range(k):
        members = rows[labels == c]
        means = members.mean()
        z = ((means - overall) / spread).sort_values(key=np.abs, ascending=False)
        profiles.append(
            {
                "cluster": f"Cluster {c + 1}",
                "size": int(len(members)),
                "share": float(len(members) / len(rows)),
                "means": {name: float(means[name]) for name in prepared["columns"]},
                "distinctive": [
                    {"column": name, "z": float(z[name]), "mean": float(means[name])}
                    for name in z.index[:2]
                ],
            }
        )
    coords, explained = pca(Z)
    return {
        "k": k,
        "silhouette": best["silhouette"],
        "quality": quality(best["silhouette"]),
        "scores": scores,
        "profiles": profiles,
        "overall": {name: float(overall[name]) for name in prepared["columns"]},
        "pca_explained": explained,
        "_labels": labels,
        "_coords": coords,
    }
