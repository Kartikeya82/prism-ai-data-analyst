"""Charts of a series: with its forecast and 95% range, with its trend line, or its
autocorrelations."""

from backend.analytics.charts.plotly_charts import _chart


def _line(x: list, y: list, name: str, **line) -> dict:
    return {"type": "scatter", "mode": "lines", "x": x, "y": y, "name": name, "line": line}


def plot_forecast(history: tuple[list, list], ahead: list[dict], value: str) -> dict:
    """History solid, forecast dashed, the 95% range shaded."""
    dates = [row["date"] for row in ahead]
    band = {
        "type": "scatter",
        "mode": "lines",
        "x": dates + dates[::-1],
        "y": [r["upper"] for r in ahead] + [r["lower"] for r in ahead[::-1]],
        "fill": "toself",
        "line": {"width": 0},
        "name": "95% range",
    }
    data = [
        band,
        _line(*history, "data"),
        _line(dates, [r["value"] for r in ahead], "forecast", dash="dash"),
    ]
    return _chart("forecast", f"Forecast of {value}", data, None, value)


def series_chart(dates: list, values: list, value: str, trend: list | None = None) -> dict:
    data = [_line(dates, values, "data")]
    if trend:
        data.append(_line(dates, trend, "trend (Sen's slope)", dash="dash"))
    return _chart("series", f"{value} over time", data, None, value)


def acf_chart(correlations: list[float], value: str) -> dict:
    lags = list(range(1, len(correlations) + 1))
    data = [{"type": "bar", "x": lags, "y": correlations, "name": "autocorrelation"}]
    return _chart("acf", f"Autocorrelation of {value}", data, "periods apart", "correlation")
