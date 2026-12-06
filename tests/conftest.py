import pytest

from orchestration import graph


@pytest.fixture(autouse=True)
def fresh_plan_cache():
    graph.PLANS.clear()
    graph.FINDINGS.clear()
