"""Registering a Parquet file where it is, without copying or reading it: for files too large to
upload. The schema comes from the file's footer (column types, row count, null counts), so nothing
but the footer is read. Parquet only: it carries its own column types, so Spark and DuckDB read
it the same way (Stage 2)."""

from pathlib import Path

import pyarrow as pa
import pyarrow.fs as pafs
import pyarrow.parquet as pq

from backend.data.schema import ColumnType, DatasetSchema


def _kind(arrow_type: pa.DataType) -> ColumnType:
    if pa.types.is_boolean(arrow_type):
        return "boolean"
    if pa.types.is_timestamp(arrow_type) or pa.types.is_date(arrow_type):
        return "datetime"
    if (
        pa.types.is_integer(arrow_type)
        or pa.types.is_floating(arrow_type)
        or pa.types.is_decimal(arrow_type)
    ):
        return "numeric"
    return "categorical"


def _schema_of(file: pq.ParquetFile, size: int) -> DatasetSchema:
    meta, schema = file.metadata, file.schema_arrow
    nulls = [0] * len(schema.names)
    for group in range(meta.num_row_groups):
        for i in range(len(nulls)):
            stats = meta.row_group(group).column(i).statistics
            nulls[i] += stats.null_count if stats and stats.has_null_count else 0
    return {
        "columns": [
            {"name": f.name, "type": _kind(f.type), "null_count": int(nulls[i])}
            for i, f in enumerate(schema)
        ],
        "row_count": meta.num_rows,
        "file_size": size,
    }


def parquet_schema(path: Path) -> DatasetSchema:
    """Raises ValueError, with a message for the user, if this is not a readable Parquet file."""
    if not path.is_absolute() or path.suffix.lower() != ".parquet":
        raise ValueError("Give the full path of a .parquet file.")
    if not path.is_file():
        raise ValueError("There is no file at that path.")
    try:
        with pq.ParquetFile(path) as file:
            return _schema_of(file, path.stat().st_size)
    except (OSError, pa.ArrowException) as error:
        raise ValueError(f"That is not a readable Parquet file: {error}") from error


def s3_schema(url: str) -> DatasetSchema:
    """The same for a Parquet object in the S3 store (only the footer is fetched)."""
    from backend.data import s3

    target = s3.split(url)
    if not target.lower().endswith(".parquet"):
        raise ValueError("Give an s3://bucket/key.parquet address.")
    try:
        fs = s3.filesystem()
        info = fs.get_file_info(target)
        if info.type != pafs.FileType.File:
            raise ValueError("There is no object at that address.")
        with pq.ParquetFile(target, filesystem=fs) as file:
            return _schema_of(file, info.size)
    except (OSError, pa.ArrowException) as error:
        raise ValueError(f"Could not read that object from the S3 store: {error}") from error
