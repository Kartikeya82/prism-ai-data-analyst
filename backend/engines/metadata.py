"""What can be known about a file before any of it is loaded: format, size, and for Parquet the
row count and column types (read from the footer, not the data). Used to pick an engine."""

from pathlib import Path


def read(path: str | Path) -> dict:
    """{"format", "size_bytes", "rows" (Parquet only), "columns" (Parquet only), "location"}."""
    path = Path(path)
    if path.suffix == ".s3":
        return _remote(path.read_text(encoding="utf-8").strip())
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


def _remote(url: str) -> dict:
    """A Parquet object in the S3 store, described from its footer."""
    import pyarrow.parquet as pq

    from backend.data import s3

    fs, target = s3.filesystem(), s3.split(url)
    info = pq.ParquetFile(target, filesystem=fs)
    return {
        "format": "parquet",
        "size_bytes": fs.get_file_info(target).size,
        "location": "s3",
        "url": url,
        "rows": info.metadata.num_rows,
        "columns": {f.name: str(f.type) for f in info.schema_arrow},
        "nullable": _nullable(info),
    }
