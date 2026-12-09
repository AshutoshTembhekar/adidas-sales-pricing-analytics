import math
import pandas as pd
import pytest

from src.pricing_engine import (
    compute_kpis,
    compute_segment_elasticities,
    compute_weighted_margin,
    estimate_log_log_elasticity,
    prepare_sales_dataframe,
    simulate_discount_impact,
    summarize_price_tiers,
)


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "retailer": ["Foot Locker", "Foot Locker", "West Gear", "West Gear", "Amazon"],
            "invoice_date": ["2021-01-15", "2021-02-15", "2021-03-15", "2020-03-15", "2021-04-15"],
            "region": ["Northeast", "Northeast", "West", "West", "South"],
            "state": ["New York", "New York", "California", "California", "Texas"],
            "product": [
                "Men's Street Footwear",
                "Women's Apparel",
                "Men's Athletic Footwear",
                "Men's Athletic Footwear",
                "Women's Street Footwear",
            ],
            "price_per_unit": [60.0, 30.0, 80.0, 45.0, 0.0],
            "units_sold": [100, 400, 50, 200, 100],
            "total_sales": [6000.0, 12000.0, 4000.0, 9000.0, 0.0],
            "operating_profit": [1800.0, 2400.0, 1000.0, 2700.0, 0.0],
            "sales_method": ["In-store", "Outlet", "Online", "Online", "Online"],
        }
    )


def test_prepare_sales_dataframe_filters_zero_rows():
    cleaned = prepare_sales_dataframe(_sample_df())
    assert len(cleaned) == 4
    assert (cleaned["price_per_unit"] > 0).all()
    assert cleaned.loc[0, "state_code"] == "NY"
    assert cleaned.loc[0, "category"] == "Footwear"


def test_weighted_margin_differs_from_unweighted_mean():
    cleaned = prepare_sales_dataframe(_sample_df())
    # Total profit = 1800 + 2400 + 1000 + 2700 = 7900
    # Total sales  = 6000 + 12000 + 4000 + 9000 = 31000
    weighted = compute_weighted_margin(cleaned)
    assert math.isclose(weighted, (7900.0 / 31000.0) * 100.0, rel_tol=1e-6)


def test_log_log_elasticity_recovers_known_slope():
    # Exact power law: Q = 1000 * P^(-1.5) => beta = -1.5
    prices = [20.0, 40.0, 60.0, 80.0]
    df = pd.DataFrame(
        {
            "price_per_unit": prices,
            "units_sold": [1000.0 * (p ** -1.5) for p in prices],
        }
    )
    res = estimate_log_log_elasticity(df)
    assert math.isclose(res["ped"], -1.5, rel_tol=1e-5)
    assert math.isclose(res["r_squared"], 1.0, rel_tol=1e-5)


def test_premium_tier_breakeven_discount_matches_interview_case():
    # Premium tier: 29.5% baseline margin, -10% price cut -> +51.3% break-even volume lift
    sim = simulate_discount_impact(
        baseline_revenue=49_370_000.0,
        baseline_margin_pct=29.5,
        price_change_pct=-10.0,
        ped_beta=-1.2,
    )
    assert math.isclose(sim["breakeven_volume_lift_pct"], 51.3, abs_tol=0.1)
    assert sim["is_accretive"] is False
    assert sim["profit_delta"] < 0


def test_segment_elasticities_and_tiers():
    cleaned = prepare_sales_dataframe(_sample_df())
    tiers = summarize_price_tiers(cleaned)
    assert len(tiers) == 4
    kpis = compute_kpis(cleaned[cleaned["year"] == 2021], cleaned[cleaned["year"] == 2020])
    assert kpis["revenue"] == 22000.0
    seg = compute_segment_elasticities(cleaned, group_cols=["sales_method"])
    assert "PED_Beta" in seg.columns