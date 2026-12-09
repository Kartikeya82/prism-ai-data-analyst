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
    return found
