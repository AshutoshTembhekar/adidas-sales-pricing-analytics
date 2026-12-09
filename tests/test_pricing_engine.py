"""Offline unit tests for src/pricing_engine.py (no network, no CSV needed)."""
import math

import numpy as np
import pandas as pd
import pytest

from src.pricing_engine import (
    CATEGORY,
    CHANNEL,
    POOLED_LABEL,
    PRICE,
    PROFIT,
    TIER,
    UNITS,
    assign_price_tier,
    break_even_lift,
    break_even_table,
    classify_elasticity,
    clean_transactions,
    discount_table,
    discount_verdict,
    elasticity_by_segment,
    fit_log_log,
    headline_metrics,
    operating_margin,
    tier_summary,
    yearly_summary,
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def simulate(beta: float, n: int, noise: float, seed: int = 0):
    """Constant-elasticity demand: ln Q = 3 + beta * ln P + noise."""
    rng = np.random.default_rng(seed)
    price = rng.uniform(20, 80, n)
    units = np.exp(3 + beta * np.log(price) + rng.normal(0, noise, n))
    return price, units


def raw_frame(**overrides) -> pd.DataFrame:
    data = {
        "Product": ["Men's Street Footwear", "Women's Apparel", "Men's Athletic Footwear", "Women's Apparel"],
        "Sales Method": ["In-store", "Online", "Outlet", "Outlet"],
        "Invoice Date": ["1/1/2020", "6/1/2020", "1/1/2021", "6/1/2021"],
        "Price per Unit": [50.0, 40.0, 60.0, 30.0],
        "Units Sold": [100, 200, 150, 300],
        "Operating Profit": [1500.0, 3000.0, 3000.0, 3000.0],
    }
    data.update(overrides)
    return pd.DataFrame(data)


# --------------------------------------------------------------------------- #
# Cleaning
# --------------------------------------------------------------------------- #
def test_cleaning_report_adds_up():
    raw = raw_frame()
    extra = pd.DataFrame(
        {
            "Product": ["Men's Apparel"] * 3,
            "Sales Method": ["Online"] * 3,
            "Invoice Date": ["1/1/2020"] * 3,
            "Price per Unit": [0.0, 25.0, np.nan],
            "Units Sold": [10, 0, 10],
            "Operating Profit": [1.0, 1.0, 1.0],
        }
    )
    df, report = clean_transactions(pd.concat([raw, extra], ignore_index=True))
    assert report.rows_raw == 7
    assert report.rows_clean == len(df) == 4
    assert report.dropped == {
        "missing_or_non_numeric": 1,
        "non_positive_price": 1,
        "non_positive_units": 1,
    }
    assert sum(report.dropped.values()) == report.rows_dropped


def test_cleaning_parses_currency_strings_and_derives_segments():
    raw = raw_frame(**{"Price per Unit": ["$50.00", "$40.00", "$60.00", "$30.00"]})
    raw["Operating Profit"] = ["1,500", "3,000", "3,000", "3,000"]
    df, _ = clean_transactions(raw)
    assert df[PRICE].tolist() == [50.0, 40.0, 60.0, 30.0]
    assert df[PROFIT].sum() == 10500
    assert df[CATEGORY].tolist() == ["Footwear", "Apparel", "Footwear", "Apparel"]
    assert df[CHANNEL].tolist() == ["In-store", "Online", "Outlet", "Outlet"]


def test_missing_required_column_raises():
    with pytest.raises(KeyError):
        clean_transactions(raw_frame().drop(columns=["Units Sold"]))


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def test_operating_margin_is_revenue_weighted_not_averaged():
    df, _ = clean_transactions(raw_frame())
    revenue = 50 * 100 + 40 * 200 + 60 * 150 + 30 * 300
    assert operating_margin(df) == pytest.approx(10500 / revenue)
    assert headline_metrics(df)["revenue"] == pytest.approx(revenue)


def test_yearly_summary_yoy():
    df, _ = clean_transactions(raw_frame())
    ys = yearly_summary(df)
    assert list(ys.index) == [2020, 2021]
    rev_2020, rev_2021 = 50 * 100 + 40 * 200, 60 * 150 + 30 * 300
    assert ys.loc[2021, "revenue_yoy_pct"] == pytest.approx((rev_2021 - rev_2020) / rev_2020 * 100)


def test_price_tier_boundaries():
    tiers = assign_price_tier(pd.Series([34.99, 35.0, 49.99, 50.0, 69.99, 70.0, 200.0]))
    assert tiers.astype(str).tolist() == ["Budget", "Core", "Core", "Premium", "Premium", "High-End", "High-End"]


def test_tier_summary_reports_context_columns():
    df, _ = clean_transactions(raw_frame())
    ts = tier_summary(df)
    assert {"transactions", "units_per_transaction", "products", "operating_margin"} <= set(ts.columns)
    assert ts["transactions"].sum() == len(df)
    assert ts["revenue_share"].sum() == pytest.approx(1.0)
    assert TIER not in ts.columns  # tier is the index


# --------------------------------------------------------------------------- #
# Elasticity
# --------------------------------------------------------------------------- #
def test_fit_recovers_known_elastic_slope():
    price, units = simulate(beta=-1.5, n=3000, noise=0.3)
    fit = fit_log_log(price, units)
    assert fit.elasticity == pytest.approx(-1.5, abs=0.05)
    assert fit.ci_low < -1.5 < fit.ci_high
    assert fit.verdict == "Elastic"
    assert 0 < fit.r2 < 1


def test_fit_recovers_known_inelastic_slope():
    price, units = simulate(beta=-0.4, n=3000, noise=0.3)
    fit = fit_log_log(price, units)
    assert fit.elasticity == pytest.approx(-0.4, abs=0.05)
    assert fit.verdict == "Inelastic"


def test_noisy_small_sample_is_inconclusive_not_elastic():
    price, units = simulate(beta=-1.0, n=60, noise=1.2, seed=0)
    fit = fit_log_log(price, units)
    assert fit.ci_low < -1.0 < fit.ci_high
    assert fit.verdict == "Inconclusive"


def test_positive_slope_is_flagged_as_confounded():
    price, units = simulate(beta=0.8, n=2000, noise=0.3)
    assert fit_log_log(price, units).verdict == "Confounded (positive slope)"


def test_insufficient_and_degenerate_inputs():
    price, units = simulate(beta=-1.0, n=10, noise=0.2)
    assert fit_log_log(price, units).verdict == "Insufficient data"
    assert fit_log_log([40.0] * 50, list(range(1, 51))).verdict == "No price variation"
    assert math.isnan(fit_log_log(price, units).elasticity)


def test_non_positive_values_are_ignored_by_fit():
    price, units = simulate(beta=-1.2, n=500, noise=0.2)
    price = np.append(price, [0.0, -5.0])
    units = np.append(units, [10.0, 10.0])
    assert fit_log_log(price, units).n == 500


def test_classifier_rules():
    assert classify_elasticity(-2.0, -2.5, -1.5) == "Elastic"
    assert classify_elasticity(-0.5, -0.8, -0.2) == "Inelastic"
    assert classify_elasticity(-1.0, -1.4, -0.6) == "Inconclusive"
    assert classify_elasticity(0.3, 0.1, 0.5) == "Confounded (positive slope)"


def test_segment_table_includes_pooled_row_and_respects_min_obs():
    rng = np.random.default_rng(1)
    n = 400
    df = pd.DataFrame(
        {
            CHANNEL: rng.choice(["Online", "Outlet"], n),
            CATEGORY: rng.choice(["Footwear", "Apparel"], n),
            PRICE: rng.uniform(20, 80, n),
        }
    )
    df[UNITS] = np.exp(3 - 1.3 * np.log(df[PRICE]) + rng.normal(0, 0.3, n))
    df[PROFIT] = df[PRICE] * df[UNITS] * 0.3
    df["Revenue"] = df[PRICE] * df[UNITS]

    table = elasticity_by_segment(df)
    assert len(table) == 5  # 4 segments + pooled
    assert table.iloc[-1][CATEGORY] == POOLED_LABEL
    assert (table["n"].iloc[:-1] > 30).all()

    strict = elasticity_by_segment(df, min_obs=10_000)
    assert (strict["verdict"] == "Insufficient data").all()


# --------------------------------------------------------------------------- #
# Break-even & discount verdicts
# --------------------------------------------------------------------------- #
def test_break_even_matches_published_example():
    # 10 % cut on a 29.5 %-margin tier needs about +51.3 % volume.
    assert break_even_lift(-0.10, 0.295) == pytest.approx(0.5128, abs=1e-3)


def test_break_even_keeps_profit_unchanged():
    margin, dp = 0.30, -0.15
    lift = break_even_lift(dp, margin)
    price, cost, units = 100.0, 70.0, 1000.0  # margin = 30 %
    before = (price - cost) * units
    after = (price * (1 + dp) - cost) * units * (1 + lift)
    assert after == pytest.approx(before)


def test_break_even_edge_cases():
    assert break_even_lift(0.0, 0.3) == 0.0
    assert math.isinf(break_even_lift(-0.30, 0.295))  # cut exceeds unit margin
    assert break_even_lift(0.05, 0.30) < 0  # a price rise can absorb volume loss
    with pytest.raises(ValueError):
        break_even_lift(-0.1, 0.0)
    with pytest.raises(ValueError):
        break_even_lift(-1.0, 0.3)


def test_break_even_is_cheaper_with_contribution_margin():
    assert break_even_lift(-0.10, 0.40) < break_even_lift(-0.10, 0.295)


def test_break_even_table_shape():
    table = break_even_table(0.30)
    assert list(table.columns) == ["discount", "required_volume_lift"]
    assert table["required_volume_lift"].is_monotonic_increasing


def test_discount_verdict_three_outcomes():
    # Strongly elastic: even the least elastic end of the CI beats the hurdle.
    profitable = discount_verdict(-4.0, -4.4, -3.6, delta_price=-0.10, margin=0.40)
    assert profitable.verdict == "Profitable"
    # Inelastic: even the most elastic end falls short.
    unprofitable = discount_verdict(-0.4, -0.6, -0.2, delta_price=-0.10, margin=0.40)
    assert unprofitable.verdict == "Unprofitable"
    # Wide interval straddles the hurdle.
    inconclusive = discount_verdict(-2.5, -4.5, -0.5, delta_price=-0.10, margin=0.40)
    assert inconclusive.verdict == "Inconclusive"


def test_discount_verdict_guards():
    assert discount_verdict(-2, -3, -1, -0.30, 0.295).verdict.startswith("Unprofitable (discount exceeds")
    assert discount_verdict(float("nan"), float("nan"), float("nan"), -0.1, 0.3).verdict == "Insufficient data"
    with pytest.raises(ValueError):
        discount_verdict(-2, -3, -1, 0.10, 0.3)


def test_discount_table_fixed_cost_share_lowers_hurdle():
    segs = pd.DataFrame(
        [{CHANNEL: "Outlet", CATEGORY: "Footwear", "operating_margin": 0.25, "elasticity": -2.0, "ci_low": -2.4, "ci_high": -1.6}]
    )
    base = discount_table(segs, -0.10, fixed_cost_share=0.0).iloc[0]
    adjusted = discount_table(segs, -0.10, fixed_cost_share=0.10).iloc[0]
    assert adjusted["required_lift"] < base["required_lift"]
    assert adjusted["margin_used"] == pytest.approx(0.35)