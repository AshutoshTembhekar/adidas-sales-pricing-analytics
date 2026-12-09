from __future__ import annotations

import numpy as np
import pandas as pd

US_STATE_ABBREV: dict[str, str] = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA",
    "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
    "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO",
    "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ",
    "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH",
    "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC",
    "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT",
    "Virginia": "VA", "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}

PRICE_TIER_BINS: list[float] = [0.0, 35.0, 50.0, 70.0, float("inf")]
PRICE_TIER_LABELS: list[str] = [
    "Budget (<$35)",
    "Core ($35-$50)",
    "Premium ($50-$70)",
    "High-End ($70+)",
]


def classify_category(product_name: str) -> str:
    """Map product line names into standardized commercial categories."""
    if "Footwear" in product_name:
        return "Footwear"
    if "Apparel" in product_name:
        return "Apparel"
    return "Accessories"


def prepare_sales_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and enrich raw retail transactions, filtering zero-value rows for log-domain safety."""
    cleaned = df.copy()
    cleaned = cleaned[
        (cleaned["price_per_unit"] > 0)
        & (cleaned["units_sold"] > 0)
        & (cleaned["total_sales"] > 0)
    ].copy()

    cleaned["invoice_date"] = pd.to_datetime(cleaned["invoice_date"])
    cleaned["year"] = cleaned["invoice_date"].dt.year
    cleaned["month_num"] = cleaned["invoice_date"].dt.month
    cleaned["month_name"] = cleaned["invoice_date"].dt.strftime("%b")
    cleaned["category"] = cleaned["product"].astype(str).apply(classify_category)
    cleaned["state_code"] = cleaned["state"].map(US_STATE_ABBREV)
    cleaned["price_tier"] = pd.cut(
        cleaned["price_per_unit"],
        bins=PRICE_TIER_BINS,
        labels=PRICE_TIER_LABELS,
        right=True,
    )
    return cleaned


def compute_weighted_margin(df: pd.DataFrame) -> float:
    """Compute revenue-weighted operating margin (%) = SUM(operating_profit) / SUM(total_sales) * 100."""
    total_rev = float(df["total_sales"].sum())
    if total_rev <= 0:
        return 0.0
    total_prof = float(df["operating_profit"].sum())
    return (total_prof / total_rev) * 100.0


def compute_kpis(
    df_current: pd.DataFrame, df_prior: pd.DataFrame | None = None
) -> dict[str, float]:
    """Compute top-line KPIs and YoY deltas."""
    curr_rev = float(df_current["total_sales"].sum())
    curr_prof = float(df_current["operating_profit"].sum())
    curr_units = float(df_current["units_sold"].sum())
    curr_margin = compute_weighted_margin(df_current)

    if df_prior is not None and not df_prior.empty:
        prior_rev = float(df_prior["total_sales"].sum())
        prior_prof = float(df_prior["operating_profit"].sum())
        prior_units = float(df_prior["units_sold"].sum())
        prior_margin = compute_weighted_margin(df_prior)

        rev_yoy = ((curr_rev - prior_rev) / prior_rev * 100.0) if prior_rev > 0 else 0.0
        prof_yoy = ((curr_prof - prior_prof) / prior_prof * 100.0) if prior_prof > 0 else 0.0
        units_yoy = ((curr_units - prior_units) / prior_units * 100.0) if prior_units > 0 else 0.0
        margin_diff = curr_margin - prior_margin
    else:
        rev_yoy = prof_yoy = units_yoy = margin_diff = 0.0

    return {
        "revenue": curr_rev,
        "profit": curr_prof,
        "units": curr_units,
        "margin_pct": curr_margin,
        "rev_yoy": rev_yoy,
        "prof_yoy": prof_yoy,
        "units_yoy": units_yoy,
        "margin_diff": margin_diff,
    }


def summarize_price_tiers(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate revenue, profit, units, and weighted margin across commercial price tiers."""
    working = df.copy()
    if "price_tier" not in working.columns:
        working["price_tier"] = pd.cut(
            working["price_per_unit"],
            bins=PRICE_TIER_BINS,
            labels=PRICE_TIER_LABELS,
            right=True,
        )

    summary = (
        working.groupby("price_tier", observed=False)
        .agg(
            Total_Revenue=("total_sales", "sum"),
            Total_Profit=("operating_profit", "sum"),
            Units_Sold=("units_sold", "sum"),
            Avg_Price=("price_per_unit", "mean"),
        )
        .reset_index()
        .rename(columns={"price_tier": "tier"})
    )
    summary["Margin_%"] = np.where(
        summary["Total_Revenue"] > 0,
        (summary["Total_Profit"] / summary["Total_Revenue"]) * 100.0,
        0.0,
    ).round(1)
    summary["Revenue_$M"] = (summary["Total_Revenue"] / 1e6).round(2)
    summary["Avg_Price_$"] = summary["Avg_Price"].round(2)
    return summary


def estimate_log_log_elasticity(df: pd.DataFrame) -> dict[str, float]:
    """
    Estimate point Price Elasticity of Demand (beta) via OLS on log-transformed demand:
        ln(Q_i) = alpha + beta * ln(P_i) + eps_i
    """
    valid = df[(df["price_per_unit"] > 0) & (df["units_sold"] > 0)]
    n = len(valid)
    if n < 3:
        return {"ped": 0.0, "abs_ped": 0.0, "r_squared": 0.0, "n": float(n)}

    log_p = np.log(valid["price_per_unit"].to_numpy(dtype=float))
    log_q = np.log(valid["units_sold"].to_numpy(dtype=float))

    p_var = float(np.var(log_p))
    if p_var <= 1e-12:
        return {"ped": 0.0, "abs_ped": 0.0, "r_squared": 0.0, "n": float(n)}

    slope, intercept = np.polyfit(log_p, log_q, 1)
    y_pred = intercept + slope * log_p
    ss_res = float(np.sum((log_q - y_pred) ** 2))
    ss_tot = float(np.sum((log_q - np.mean(log_q)) ** 2))
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

    return {
        "ped": float(slope),
        "abs_ped": float(abs(slope)),
        "r_squared": float(r_squared),
        "n": float(n),
    }


def compute_segment_elasticities(
    df: pd.DataFrame, group_cols: list[str] | None = None
) -> pd.DataFrame:
    """Estimate within-segment PED to eliminate cross-product/channel composition bias."""
    if group_cols is None:
        group_cols = ["sales_method", "category"]

    rows: list[dict[str, object]] = []
    for keys, group in df.groupby(group_cols, observed=True):
        if not isinstance(keys, tuple):
            keys = (keys,)
        stats = estimate_log_log_elasticity(group)
        row: dict[str, object] = dict(zip(group_cols, keys))
        row["Transactions"] = int(stats["n"])
        row["Avg_Price_$"] = round(float(group["price_per_unit"].mean()), 2)
        row["Weighted_Margin_%"] = round(compute_weighted_margin(group), 1)
        row["PED_Beta"] = round(stats["ped"], 3)
        row["Abs_PED"] = round(stats["abs_ped"], 3)
        row["Regime"] = (
            "Elastic (|PED| > 1)" if stats["abs_ped"] > 1.0 else "Inelastic (|PED| <= 1)"
        )
        rows.append(row)

    return pd.DataFrame(rows).sort_values(by="Abs_PED", ascending=False).reset_index(drop=True)


def simulate_discount_impact(
    baseline_revenue: float,
    baseline_margin_pct: float,
    price_change_pct: float,
    ped_beta: float,
) -> dict[str, float | bool]:
    """
    Evaluate profit impact and break-even volume threshold for a proposed price change.
    - price_change_pct: e.g., -10.0 for a 10% price cut
    - ped_beta: signed elasticity (typically negative, e.g., -1.25)
    """
    dp = price_change_pct / 100.0
    margin = baseline_margin_pct / 100.0
    baseline_profit = baseline_revenue * margin

    # Break-even condition: dQ_be = -dP / (margin + dP)
    denom = margin + dp
    if denom <= 0:
        breakeven_lift_pct = float("inf")
    elif dp >= 0:
        # For price increases, max tolerable volume drop before profit shrinks
        breakeven_lift_pct = (-dp / denom) * 100.0
    else:
        breakeven_lift_pct = (-dp / denom) * 100.0

    # Log-linear exact demand response: Q_new / Q_0 = (1 + dP)^beta
    if 1.0 + dp > 0:
        expected_lift_pct = (((1.0 + dp) ** ped_beta) - 1.0) * 100.0
    else:
        expected_lift_pct = 0.0

    new_revenue = baseline_revenue * (1.0 + dp) * (1.0 + expected_lift_pct / 100.0)
    # Unit cost assumed constant: new_margin_rate = (P*(1+dP) - C) / (P*(1+dP)) = (margin + dP) / (1 + dP)
    new_margin_rate = (margin + dp) / (1.0 + dp) if (1.0 + dp) > 0 else 0.0
    projected_profit = new_revenue * new_margin_rate
    profit_delta = projected_profit - baseline_profit

    return {
        "breakeven_volume_lift_pct": round(breakeven_lift_pct, 1),
        "expected_volume_lift_pct": round(expected_lift_pct, 1),
        "projected_profit": round(projected_profit, 2),
        "profit_delta": round(profit_delta, 2),
        "is_accretive": bool(profit_delta > 0),
    }