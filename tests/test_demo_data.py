from pathlib import Path

import pandas as pd
import pytest

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"


@pytest.fixture(scope="module")
def df():
    return pd.read_csv(CSV, parse_dates=["order_date"])


def test_shape_and_columns(df):
    assert list(df.columns) == [
        "order_date",
        "product_category",
        "product_name",
        "region",
        "sales_rep",
        "units_sold",
        "unit_price",
        "revenue",
        "discount_pct",
        "customer_segment",
        "returned",
    ]
    assert len(df) == 50_000


def test_missing_discounts_about_8_percent(df):
    assert 0.07 < df["discount_pct"].isna().mean() < 0.09
    assert df.drop(columns="discount_pct").notna().all().all()


def test_duplicates_about_1_percent(df):
    assert df.duplicated().sum() == 500


def test_units_strongly_correlated_with_revenue(df):
    assert df["units_sold"].corr(df["revenue"]) > 0.7


def test_regions_differ_in_revenue(df):
    means = df.groupby("region")["revenue"].mean()
    assert means.max() / means.min() > 1.2


def test_q4_is_the_peak_season(df):
    monthly = df.groupby(df["order_date"].dt.month)["revenue"].sum()
    assert monthly.loc[[10, 11, 12]].mean() > 1.25 * monthly.loc[1:9].mean()


def test_demo_orders_has_a_pattern_to_find():
    demo = pd.read_csv(CSV.with_name("demo_orders.csv"))
    assert len(demo) == 5_000 and list(demo.columns)[-1] == "returned"
    likely = (demo["discount_pct"] >= 0.15) & (demo["units_sold"] >= 30)
    assert demo.loc[likely, "returned"].mean() > 0.75
    assert demo.loc[~likely, "returned"].mean() < 0.08
