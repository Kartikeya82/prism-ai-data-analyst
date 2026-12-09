from fastapi import APIRouter

from backend.engines import spark_status

router = APIRouter(prefix="/engines")


@router.get("/spark")
def spark() -> dict:
    """Whether Spark can run here: state (missing, off, starting, ready, failed) and the reason."""
    return spark_status.status()
