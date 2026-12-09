"""What can be known about a file before any of it is loaded: format, size, and for Parquet the
row count and column types (read from the footer, not the data). Used to pick an engine."""

from pathlib import Path


def read(path: str | Path) -> dict:
    """{"format", "size_bytes", "rows" (Parquet only), "columns" (Parquet only), "location"}."""
    path = Path(path)
    found = {
        "format": path.suffix.lower().lstrip(".") or "unknown",
        "size_bytes": path.stat().st_size,
        "location": "local",
    }
    if found["format"] == "parquet":
        import pyarrow.parquet as pq

        info = pq.ParquetFile(path)
        found["rows"] = info.metadata.num_rows
        found["columns"] = {f.name: str(f.type) for f in info.schema_arrow}
        found["nullable"] = _nullable(info)
    return found


def _nullable(info) -> set[str]:
    """Columns that hold nulls, or whose statistics do not say they hold none."""
    names = info.schema_arrow.names
    holds = set()
    for group in range(info.metadata.num_row_groups):
        for index, name in enumerate(names):
            stats = info.metadata.row_group(group).column(index).statistics
            if stats is None or not stats.has_null_count or stats.null_count:
                holds.add(name)
    return holds
