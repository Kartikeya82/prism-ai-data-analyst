"""Uploads a Parquet file to the local the S3 store of the Spark cluster profile.

    python scripts/upload_to_s3.py path/to/orders.parquet

Prints the s3:// address to register:  POST /datasets/register  {"path": "s3://prism/orders.parquet"}
the S3 store's keys are read from .env (S3_ACCESS_KEY, S3_SECRET_KEY) and are not printed.
"""

import argparse
import os
import sys
from pathlib import Path

import pyarrow.fs as pafs

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.data import s3  # noqa: E402


def load_env() -> None:
    env = Path(__file__).resolve().parents[1] / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() and not name.startswith("#"):
                os.environ.setdefault(name.strip(), value.strip())


def upload(path: Path, key: str | None = None) -> str:
    load_env()
    fs = s3.filesystem()
    fs.create_dir(s3.BUCKET)
    target = f"{s3.BUCKET}/{key or path.name}"
    with path.open("rb") as source, fs.open_output_stream(target) as out:
        while chunk := source.read(8 * 1024 * 1024):
            out.write(chunk)
    assert fs.get_file_info(target).type == pafs.FileType.File
    return f"s3://{target}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--key", help="the object name (default: the file name)")
    arguments = parser.parse_args()
    print(upload(arguments.path, arguments.key))
