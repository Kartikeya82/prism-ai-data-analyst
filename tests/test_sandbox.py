import socket
import time
from pathlib import Path

import pytest

from backend.data.duckdb_runner import run_sql
from backend.execution import sandbox

CSV = str(Path(__file__).parent.parent / "data" / "retail_sales.csv")


def test_returns_result_and_output():
    assert sandbox.run(sum, [1, 2])["result"] == 3
    done = sandbox.run(print, "hi")
    assert done["stdout"] == "hi\n" and done["seconds"] > 0


def test_failure_is_reported():
    with pytest.raises(sandbox.ExecutionError, match="ValueError"):
        sandbox.run(int, "x")


def test_short_timeout():
    with pytest.raises(sandbox.ExecutionTimeout):
        sandbox.run(time.sleep, 30, timeout=2)


def test_sleep_120_times_out_at_60():
    """The plan's Week 3 check, with the real limit."""
    started = time.monotonic()
    with pytest.raises(sandbox.ExecutionTimeout):
        sandbox.run(time.sleep, 120)
    assert 60 <= time.monotonic() - started < 75


@pytest.mark.skipif(sandbox.resource is None, reason="no memory limit on Windows")
def test_memory_limit():
    with pytest.raises(sandbox.ExecutionMemoryExceeded):
        sandbox.run(bytearray, 3 * 1024**3)


def test_network_refused():
    with pytest.raises(sandbox.ExecutionError, match="Network access is disabled"):
        sandbox.run(socket.create_connection, ("127.0.0.1", 9))


def test_runs_sql():
    result = sandbox.run(run_sql, "SELECT COUNT(*) AS n FROM data", CSV)["result"]
    assert result["n"][0] == 50000


def _fit_the_model_libraries():
    """Imports scikit-learn, statsmodels and xgboost and fits a tiny model with each: on Linux this
    runs under the 2 GB address-space limit, which large numeric libraries can exceed."""
    import numpy as np
    import statsmodels.api as sm
    import xgboost
    from sklearn.linear_model import LogisticRegression

    x = np.arange(40.0).reshape(-1, 1)
    y = (x[:, 0] % 3 == 0).astype(int)
    sm.OLS(x[:, 0], sm.add_constant(x)).fit()
    LogisticRegression().fit(x, y)
    xgboost.XGBClassifier(n_estimators=3, n_jobs=1).fit(x, y)
    return True


def test_model_libraries_fit_inside_the_sandbox():
    assert sandbox.run(_fit_the_model_libraries)["result"] is True
