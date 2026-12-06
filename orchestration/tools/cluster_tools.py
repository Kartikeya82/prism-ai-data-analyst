"""Clustering. The interface was agreed before any computation was written.

The columns are the numeric ones that can carry a grouping and k is chosen by silhouette score, both
by rules in code: a model supplies at most the column names. The silhouette scores, inertia, cluster
sizes and profiles are recomputed by an independent verifier; the cluster assignments come from
scikit-learn's KMeans (seed 42) alone.
"""

from typing import TypedDict

from backend.analytics.charts import model_charts
from backend.analytics.charts.plotly_charts import Chart
from backend.analytics.ml import clustering
from backend.analytics.validation import verifier
from backend.execution import sandbox
from orchestration.tools.eda_tools import (
    _NAMES,
    SourceInput,
    ValidationResult,
    _load,
    _locate,
    _spec,
)
from orchestration.tools.regression_tools import Excluded


class ClusterInput(SourceInput, total=False):
    """`columns` are the numeric columns to group rows by (every usable numeric column if absent)."""

    columns: list[str] | None


class ClusterScore(TypedDict):
    k: int
    silhouette: float  # mean silhouette, from -1 to 1; higher is better separated
    inertia: float  # squared distance to the cluster centres, in standardised units


class DistinctiveColumn(TypedDict):
    column: str
    z: float  # how many standard deviations the cluster's mean is from the overall mean
    mean: float


class ClusterProfile(TypedDict):
    cluster: str  # "Cluster 1" is the largest
    size: int
    share: float
    means: dict[str, float]  # per column, in the data's own units
    distinctive: list[DistinctiveColumn]  # the two columns that set it apart most


class ClusterOutput(TypedDict):
    """k is the number of clusters from 2 to 8 with the highest silhouette (the smaller on a tie).
    quality: strong (silhouette 0.5 or more), reasonable (0.25 or more) or weak, which means the rows
    show no real groups. At most 3,000 rows are used, a random sample (sampled). Rows with a gap are
    dropped and counted. pca_explained is the share of variation on each chart axis."""

    columns: list[str]
    excluded: list[Excluded]
    n_rows: int
    n_used: int
    sampled: bool
    n_dropped: int
    dropped_rows_warning: str | None
    k: int
    silhouette: float
    quality: str
    scores: list[ClusterScore]
    profiles: list[ClusterProfile]
    overall: dict[str, float]
    pca_explained: list[float]
    validation: ValidationResult
    charts: list[Chart]  # the clusters on two components, then silhouette by k


def cluster_data(args: ClusterInput) -> ClusterOutput:
    """Groups rows by k-means on standardised numeric columns, choosing k by silhouette."""
    return sandbox.run(_cluster, _locate(args), args.get("columns"))["result"]


def _cluster(source: dict, wanted: list[str] | None) -> ClusterOutput:
    frame = _load(source)
    prepared = clustering.prepare(frame, wanted)
    found = clustering.cluster(prepared)
    labels, coords = found.pop("_labels"), found.pop("_coords")
    keys = (
        "columns",
        "excluded",
        "n_rows",
        "n_used",
        "sampled",
        "n_dropped",
        "dropped_rows_warning",
    )
    output = {**{key: prepared[key] for key in keys}, **found}
    output["validation"], art = verifier.verify_clustering(frame, output)
    charts = [
        model_charts.clusters_chart(coords, labels, output["k"], output["pca_explained"]),
        model_charts.silhouette_chart(output["scores"], output["k"]),
    ]
    verdicts = verifier.verify_cluster_charts(output, charts, art["labels"])
    output["charts"] = [{**c, "validation": v} for c, v in zip(charts, verdicts)]
    return output


SPECS = [
    _spec(
        "cluster_data",
        "Find groups of similar rows (clusters) from the numeric columns; the number of groups is chosen by rule. Name columns only if the user did.",
        columns=_NAMES,
    ),
]
