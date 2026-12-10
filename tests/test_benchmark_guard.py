"""The slowdown guard's judgement; the timings themselves are not run in tests."""

from benchmarks.guard import slower


def row(seconds, error=None):
    return {
        "size": "small",
        "operation": "describe",
        "asked": "default",
        "median_seconds": seconds,
        "error": error,
    }


def test_past_the_margin_and_the_noise_is_a_slowdown():
    assert slower([row(1.0)], [row(1.8)]) == ["small describe default: took 1.0 s, now 1.8 s"]


def test_within_the_margin_or_the_noise_is_not():
    assert slower([row(1.0)], [row(1.4)]) == []
    assert slower([row(0.1)], [row(0.3)]) == []  # three times, but a fifth of a second


def test_an_operation_that_stopped_working_is_reported():
    assert "now fails (boom)" in slower([row(1.0)], [row(None, "boom")])[0]
