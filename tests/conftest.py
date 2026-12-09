import pytest

from backend.engines import strategy
from orchestration import graph
from orchestration.tracking import mlflow_logger


@pytest.fixture(autouse=True)
def no_tracking(monkeypatch):
    """Tests never write runs to the real .prism store."""
    monkeypatch.setattr(mlflow_logger, "ENABLED", False)


@pytest.fixture(autouse=True)
def fresh_plan_cache():
    graph.PLANS.clear()
    graph.FINDINGS.clear()
    strategy.RESULTS.clear()
