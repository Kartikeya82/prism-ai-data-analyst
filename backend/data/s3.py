"""The local S3 store (SeaweedFS) of the Spark cluster profile (docker compose --profile spark). Keys come from
the environment (.env) and are never logged or shown. Only the footer of a Parquet file is read here.
"""

import os

import pyarrow.fs as pafs

BUCKET = "prism"


def filesystem() -> pafs.S3FileSystem:
    access, secret = os.environ.get("S3_ACCESS_KEY"), os.environ.get("S3_SECRET_KEY")
    if not access or not secret:
        raise ValueError("Set S3_ACCESS_KEY and S3_SECRET_KEY in .env to use the S3 store.")
    return pafs.S3FileSystem(
        access_key=access,
        secret_key=secret,
        endpoint_override=os.environ.get("S3_ENDPOINT", "localhost:8333"),
        scheme="http",
        allow_bucket_creation=True,
    )


def split(url: str) -> str:
    """`bucket/key` of an s3:// or s3a:// URL."""
    for prefix in ("s3a://", "s3://"):
        if url.startswith(prefix):
            return url[len(prefix) :]
    raise ValueError("Give an s3://bucket/key.parquet address.")
