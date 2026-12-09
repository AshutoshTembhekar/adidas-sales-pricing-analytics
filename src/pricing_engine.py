"""Pricing & econometrics engine for the Adidas US sales analysis.

Everything here is pure pandas / NumPy (no Streamlit, no plotting) so it can be
unit-tested offline and reused by the dashboard, the report script and notebooks.

Conventions
-----------
* Margins and price changes are **fractions** (0.295 == 29.5 %, -0.10 == a 10 % cut).
* Elasticity estimates are **associational**: prices in this data were not set
  experimentally, so a log-log slope describes how units co-vary with price
  inside a segment, not what would happen if the price were changed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Schema
# --------------------------------------------------------------------------- #
PRICE = "Price per Unit"
UNITS = "Units Sold"
PROFIT = "Operating Profit"
PRODUCT = "Product"
METHOD = "Sales Method"
DATE = "Invoice Date"

CHANNEL = "Sales Channel"
CATEGORY = "Product Category"
REVENUE = "Revenue"
TIER = "Price Tier"
YEAR = "Year"

REQUIRED_COLUMNS = (PRICE, UNITS, PROFIT)

SNAKE_TO_TITLE_COLUMNS = {
    "price_per_unit": PRICE,
    "units_sold": UNITS,
    "operating_profit": PROFIT,
    "product": PRODUCT,
    "sales_method": METHOD,
    "invoice_date": DATE,
}

PRICE_TIER_BINS = [0.0, 35.0, 50.0, 70.0, np.inf]
PRICE_TIER_LABELS = ["Budget", "Core", "Premium", "High-End"]

Z_95 = 1.96  # normal approximation; fine for the sample sizes used here
MIN_OBS = 30  # below this a segment is reported as "Insufficient data"

POOLED_LABEL = "All (pooled, mix-biased)"


# --------------------------------------------------------------------------- #
# Loading & cleaning
# --------------------------------------------------------------------------- #
@dataclass
class CleaningReport:
    """What the cleaning step removed, and why."""

    rows_raw: int
    rows_clean: int
    dropped: dict[str, int] = field(default_factory=dict)

    @property
    def rows_dropped(self) -> int:
        return self.rows_raw - self.rows_clean

    def to_markdown(self) -> str:
        lines = [
            "| Step | Rows removed |",
            "| --- | ---: |",
            *(f"| {name.replace('_', ' ')} | {n:,} |" for name, n in self.dropped.items()),
            f"| **Raw rows** | {self.rows_raw:,} |",
            f"| **Clean rows** | {self.rows_clean:,} |",
        ]
        return "\n".join(lines)


def _to_number(series: pd.Series) -> pd.Series:
    """Parse numbers that may arrive as strings like '$1,200' or ' 45 '."""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    cleaned = series.astype(str).str.replace(r"[$,%\s]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def assign_price_tier(price: pd.Series) -> pd.Series:
    """Budget < 35 <= Core < 50 <= Premium < 70 <= High-End."""
    return pd.cut(
        price,
        bins=PRICE_TIER_BINS,
        labels=PRICE_TIER_LABELS,
        right=False,
    )


def _derive_segments(df: pd.DataFrame) -> pd.DataFrame:
    if CHANNEL not in df.columns:
        if METHOD not in df.columns:
            raise KeyError(f"Need '{CHANNEL}' or '{METHOD}' to build channel segments.")
        df[CHANNEL] = df[METHOD].astype(str).str.strip()
    if CATEGORY not in df.columns:
        if PRODUCT not in df.columns:
            raise KeyError(f"Need '{CATEGORY}' or '{PRODUCT}' to build category segments.")
        is_footwear = df[PRODUCT].astype(str).str.contains("footwear", case=False)
        df[CATEGORY] = np.where(is_footwear, "Footwear", "Apparel")
    return df


def clean_transactions(raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Validate, filter and enrich raw transactions.

    Rows are dropped sequentially (each row is counted under the first rule it
    breaks) so the report adds up exactly to ``rows_raw - rows_clean``.
    """
    df = raw.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(
        columns={
            k: v
            for k, v in SNAKE_TO_TITLE_COLUMNS.items()
            if k in df.columns and v not in df.columns
        }
    )

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise KeyError(f"Missing required column(s): {missing}")

    for col in REQUIRED_COLUMNS:
        df[col] = _to_number(df[col])

    rows_raw = len(df)
    dropped: dict[str, int] = {}
    rules = (
        ("missing_or_non_numeric", lambda d: d[list(REQUIRED_COLUMNS)].isna().any(axis=1)),
        ("non_positive_price", lambda d: d[PRICE] <= 0),
        ("non_positive_units", lambda d: d[UNITS] <= 0),
    )
    for name, rule in rules:
        bad = rule(df)
        dropped[name] = int(bad.sum())
        df = df.loc[~bad]

    df = _derive_segments(df.reset_index(drop=True))
    df[REVENUE] = df[PRICE] * df[UNITS]
    df[TIER] = assign_price_tier(df[PRICE])

    if DATE in df.columns:
        df[DATE] = pd.to_datetime(df[DATE], errors="coerce")
        df[YEAR] = df[DATE].dt.year
    else:
        df[YEAR] = np.nan

    return df, CleaningReport(rows_raw=rows_raw, rows_clean=len(df), dropped=dropped)


def load_transactions(path: str | Path) -> tuple[pd.DataFrame, CleaningReport]:
    """Read the CSV (UTF-8, falling back to latin-1) and clean it."""
    try:
        raw = pd.read_csv(path)
    except UnicodeDecodeError:
        raw = pd.read_csv(path, encoding="latin-1")
    return clean_transactions(raw)


# --------------------------------------------------------------------------- #
# Financial metrics
# --------------------------------------------------------------------------- #
def operating_margin(df: pd.DataFrame) -> float:
    """Revenue-weighted operating margin: sum(profit) / sum(price * units)."""
    revenue = df[REVENUE].sum()
    return float(df[PROFIT].sum() / revenue) if revenue > 0 else float("nan")


def headline_metrics(df: pd.DataFrame) -> dict[str, float]:
    return {
        "transactions": int(len(df)),
        "revenue": float(df[REVENUE].sum()),
        "operating_profit": float(df[PROFIT].sum()),
        "units": float(df[UNITS].sum()),
        "operating_margin": operating_margin(df),
    }


def yearly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Revenue, profit, units and margin by year, with YoY change columns."""
    d = df.dropna(subset=[YEAR])
    if d.empty:
        return pd.DataFrame()
    out = (
        d.groupby(d[YEAR].astype(int))
        .agg(revenue=(REVENUE, "sum"), operating_profit=(PROFIT, "sum"), units=(UNITS, "sum"))
        .sort_index()
    )
    out["operating_margin"] = out["operating_profit"] / out["revenue"]
    out["revenue_yoy_pct"] = out["revenue"].pct_change() * 100
    out["profit_yoy_pct"] = out["operating_profit"].pct_change() * 100
    out["units_yoy_pct"] = out["units"].pct_change() * 100
    out["margin_yoy_pts"] = out["operating_margin"].diff() * 100
    out.index.name = "year"
    return out


def tier_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Per-price-tier performance, including the context needed to read it.

    ``units`` alone is misleading across tiers (tiers hold different numbers of
    transactions and products), so transactions, units per transaction and
    distinct products are reported alongside.
    """
    agg = {
        "transactions": (PRICE, "size"),
        "units": (UNITS, "sum"),
        "revenue": (REVENUE, "sum"),
        "operating_profit": (PROFIT, "sum"),
    }
    if PRODUCT in df.columns:
        agg["products"] = (PRODUCT, "nunique")
    out = df.groupby(TIER, observed=True).agg(**agg)
    out["units_per_transaction"] = out["units"] / out["transactions"]
    out["revenue_share"] = out["revenue"] / out["revenue"].sum()
    out["operating_margin"] = out["operating_profit"] / out["revenue"]
    return out.reindex([t for t in PRICE_TIER_LABELS if t in out.index])


# --------------------------------------------------------------------------- #
# Elasticity (log-log OLS, heteroskedasticity-robust)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ElasticityFit:
    n: int
    elasticity: float
    se: float
    ci_low: float
    ci_high: float
    r2: float
    verdict: str


def classify_elasticity(elasticity: float, ci_low: float, ci_high: float) -> str:
    """Label a slope using its confidence interval, not its point estimate.

    * Elastic        - the whole CI sits below -1.
    * Confounded     - a positive slope: not a demand curve (mix / quality effects).
    * Inelastic      - the whole CI sits above -1 (and the slope is not positive).
    * Inconclusive   - the CI straddles -1.
    """
    if ci_high < -1.0:
        return "Elastic"
    if elasticity > 0:
        return "Confounded (positive slope)"
    if ci_low > -1.0:
        return "Inelastic"
    return "Inconclusive"


def _empty_fit(n: int, verdict: str) -> ElasticityFit:
    nan = float("nan")
    return ElasticityFit(n=n, elasticity=nan, se=nan, ci_low=nan, ci_high=nan, r2=nan, verdict=verdict)


def fit_log_log(
    price: Iterable[float],
    units: Iterable[float],
    min_obs: int = MIN_OBS,
    z: float = Z_95,
) -> ElasticityFit:
    """OLS of ln(units) on ln(price) with HC1 robust standard errors.

    Returns the slope (the price elasticity of demand), its robust standard
    error, a normal-approximation confidence interval, R-squared and a verdict.
    """
    p = np.asarray(list(price), dtype=float)
    q = np.asarray(list(units), dtype=float)
    ok = np.isfinite(p) & np.isfinite(q) & (p > 0) & (q > 0)
    x, y = np.log(p[ok]), np.log(q[ok])
    n = int(x.size)

    if n < min_obs:
        return _empty_fit(n, "Insufficient data")
    if np.ptp(x) == 0:
        return _empty_fit(n, "No price variation")

    X = np.column_stack([np.ones(n), x])
    try:
        bread = np.linalg.inv(X.T @ X)
    except np.linalg.LinAlgError:
        return _empty_fit(n, "No price variation")

    beta = bread @ (X.T @ y)
    resid = y - X @ beta
    meat = (X * (resid**2)[:, None]).T @ X
    cov = (n / (n - 2)) * bread @ meat @ bread  # HC1
    se = float(np.sqrt(cov[1, 1]))

    sst = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - float((resid**2).sum()) / sst if sst > 0 else float("nan")

    elasticity = float(beta[1])
    lo, hi = elasticity - z * se, elasticity + z * se
    return ElasticityFit(
        n=n,
        elasticity=elasticity,
        se=se,
        ci_low=lo,
        ci_high=hi,
        r2=r2,
        verdict=classify_elasticity(elasticity, lo, hi),
    )


def elasticity_by_segment(
    df: pd.DataFrame,
    min_obs: int = MIN_OBS,
    include_pooled: bool = True,
) -> pd.DataFrame:
    """Elasticity within Sales Channel x Product Category.

    The pooled row is included on purpose: comparing it with the within-segment
    rows shows how much a naive regression is driven by product/channel mix.
    """
    rows = []
    for (channel, category), g in df.groupby([CHANNEL, CATEGORY]):
        fit = fit_log_log(g[PRICE], g[UNITS], min_obs=min_obs)
        rows.append({CHANNEL: channel, CATEGORY: category, "operating_margin": operating_margin(g), **fit.__dict__})
    if include_pooled:
        fit = fit_log_log(df[PRICE], df[UNITS], min_obs=min_obs)
        rows.append({CHANNEL: "All", CATEGORY: POOLED_LABEL, "operating_margin": operating_margin(df), **fit.__dict__})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# Promotion break-even
# --------------------------------------------------------------------------- #
def break_even_lift(delta_price: float, margin: float) -> float:
    """Unit-volume change needed to keep profit unchanged after a price change.

    Derivation (unit cost c = p(1 - m) is held constant):
        profit per unit after the change = p(m + dP)
        (m + dP)(1 + dQ) = m   =>   dQ = -dP / (m + dP)

    ``margin`` should be the *contribution* margin (price minus variable cost,
    as a share of price). Operating margin also absorbs fixed costs, so using it
    overstates the lift a discount must deliver - treat that as conservative.

    Returns ``inf`` when the cut wipes out the unit margin (no volume lift can
    compensate).
    """
    if not 0 < margin <= 1:
        raise ValueError("margin must be in (0, 1].")
    if delta_price <= -1:
        raise ValueError("delta_price must be greater than -1.")
    denominator = margin + delta_price
    if denominator <= 0:
        return float("inf")
    return float(-delta_price / denominator)


def break_even_table(margin: float, discounts: Iterable[float] = (0.05, 0.10, 0.15, 0.20, 0.30)) -> pd.DataFrame:
    rows = [{"discount": d, "required_volume_lift": break_even_lift(-d, margin)} for d in discounts]
    return pd.DataFrame(rows)


@dataclass(frozen=True)
class DiscountVerdict:
    required_lift: float
    expected_lift: float
    expected_lift_low: float
    expected_lift_high: float
    verdict: str


def discount_verdict(
    elasticity: float,
    ci_low: float,
    ci_high: float,
    delta_price: float,
    margin: float,
) -> DiscountVerdict:
    """Compare the volume lift a discount needs with the lift the data suggests.

    Expected lift uses a constant-elasticity curve, Q1/Q0 = (1 + dP)^elasticity,
    evaluated at the point estimate and at both ends of the confidence interval.
    The verdict is only decisive when the *whole* interval agrees.
    """
    if delta_price >= 0:
        raise ValueError("discount_verdict is for discounts: delta_price must be negative.")
    required = break_even_lift(delta_price, margin)

    if not np.isfinite(elasticity):
        nan = float("nan")
        return DiscountVerdict(required, nan, nan, nan, "Insufficient data")

    def lift(b: float) -> float:
        return float((1.0 + delta_price) ** b - 1.0)

    expected, low, high = lift(elasticity), lift(ci_high), lift(ci_low)  # smaller |beta| -> smaller lift

    if not np.isfinite(required):
        verdict = "Unprofitable (discount exceeds unit margin)"
    elif low >= required:
        verdict = "Profitable"
    elif high < required:
        verdict = "Unprofitable"
    else:
        verdict = "Inconclusive"
    return DiscountVerdict(required, expected, low, high, verdict)


def discount_table(
    segments: pd.DataFrame,
    delta_price: float = -0.10,
    fixed_cost_share: float = 0.0,
) -> pd.DataFrame:
    """Apply :func:`discount_verdict` to every row of :func:`elasticity_by_segment`.

    ``fixed_cost_share`` converts operating margin to a contribution-margin proxy
    (``margin + fixed_cost_share``). The default of 0 uses operating margin, which
    is conservative; raise it to run a sensitivity check.
    """
    rows = []
    for _, r in segments.iterrows():
        margin = min(max(r["operating_margin"] + fixed_cost_share, 1e-6), 1.0)
        v = discount_verdict(r["elasticity"], r["ci_low"], r["ci_high"], delta_price, margin)
        rows.append(
            {
                CHANNEL: r[CHANNEL],
                CATEGORY: r[CATEGORY],
                "margin_used": margin,
                "required_lift": v.required_lift,
                "expected_lift": v.expected_lift,
                "expected_lift_low": v.expected_lift_low,
                "expected_lift_high": v.expected_lift_high,
                "verdict": v.verdict,
            }
        )
    return pd.DataFrame(rows)