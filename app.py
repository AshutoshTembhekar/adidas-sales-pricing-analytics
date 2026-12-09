import os
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.pricing_engine import (
    compute_kpis,
    compute_segment_elasticities,
    estimate_log_log_elasticity,
    prepare_sales_dataframe,
    simulate_discount_impact,
    summarize_price_tiers,
)

# ---------------------------------------------------------
# 1. Page Configuration & Dark Obsidian Theme Styling
# ---------------------------------------------------------
st.set_page_config(
    page_title="Adidas Executive Commercial Intelligence",
    page_icon="👟",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .stApp {
            background-color: #0A0A0C;
            color: #E2E8F0;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        }
        .block-container {
            padding-top: 1.8rem !important;
            padding-bottom: 2rem !important;
        }
        .header-title {
            font-size: 2.1rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            color: #FFFFFF;
            margin-bottom: 2px;
        }
        .header-subtitle {
            font-size: 0.90rem;
            font-weight: 400;
            color: #64748B;
            margin-bottom: 12px;
        }
        .kpi-card {
            background-color: #14161D;
            border: 1px solid #232733;
            border-radius: 12px;
            padding: 16px 20px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
            margin-bottom: 12px;
        }
        .kpi-title {
            font-size: 0.80rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #94A3B8;
            margin-bottom: 4px;
        }
        .kpi-value {
            font-size: 2.0rem;
            font-weight: 800;
            color: #FFFFFF;
            letter-spacing: -0.03em;
            margin-bottom: 4px;
        }
        .kpi-delta {
            font-size: 0.80rem;
            font-weight: 600;
            display: inline-flex;
            align-items: center;
            gap: 4px;
        }
        .delta-positive { color: #10B981; }
        .delta-negative { color: #EF4444; }
        section[data-testid="stSidebar"] {
            background-color: #0D0E12;
            border-right: 1px solid #1E222D;
        }
        .sidebar-brand {
            font-size: 1.4rem;
            font-weight: 900;
            letter-spacing: 0.15em;
            color: #FFFFFF;
            margin-top: 6px;
            margin-bottom: 4px;
        }
        .sidebar-slogan {
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.2em;
            color: #64748B;
            text-transform: uppercase;
            margin-bottom: 25px;
        }
        label {
            color: #94A3B8 !important;
            font-size: 0.82rem !important;
            font-weight: 600 !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_data() -> pd.DataFrame:
    df = pd.read_csv("Adidas US Sales.csv")
    return prepare_sales_dataframe(df)


raw_df = load_data()

# ---------------------------------------------------------
# 2. Sidebar Navigation & Global Scope
# ---------------------------------------------------------
ADIDAS_WHITE_LOGO_SVG = """
<svg fill="#FFFFFF" width="68" height="46" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" style="margin-bottom: 8px;">
    <path d="m24 19.535-8.697-15.07-4.659 2.687 7.145 12.383Zm-8.287 0L9.969 9.59 5.31 12.277l4.192 7.258ZM4.658 14.723l2.776 4.812H1.223L0 17.41Z"/>
</svg>
"""

with st.sidebar:
    if os.path.exists("adidas_logo.png"):
        st.image("adidas_logo.png", width=75)
    else:
        st.markdown(ADIDAS_WHITE_LOGO_SVG, unsafe_allow_html=True)

    st.markdown('<div class="sidebar-brand">ADIDAS</div>', unsafe_allow_html=True)
    st.markdown('<div class="sidebar-slogan">IMPOSSIBLE IS NOTHING</div>', unsafe_allow_html=True)

    st.markdown("### ⚙️ Global Scope")
    selected_year = st.selectbox("Fiscal Year", options=["All Years", 2021, 2020], index=0)
    channel_options = ["All"] + sorted(raw_df["sales_method"].unique().tolist())
    selected_channel = st.selectbox("Sales Channel", options=channel_options, index=0)

if selected_year != "All Years":
    df_current = raw_df[raw_df["year"] == selected_year].copy()
    df_prior = raw_df[raw_df["year"] == (selected_year - 1)].copy()
else:
    df_current = raw_df.copy()
    df_prior = pd.DataFrame()

# ---------------------------------------------------------
# 3. Top Header & Dropdown Slicers
# ---------------------------------------------------------
col_header, col_f1, col_f2, col_f3 = st.columns([2.5, 1, 1, 1])

with col_header:
    st.markdown('<div class="header-title">Adidas Sales Dashboard</div>', unsafe_allow_html=True)
    subtitle_suffix = (
        f"Fiscal Year: {selected_year}"
        if selected_year != "All Years"
        else "Full Multi-Year Scope (2020-2021)"
    )
    st.markdown(
        f'<div class="header-subtitle">Performance Overview | Commercial Intelligence ({subtitle_suffix})</div>',
        unsafe_allow_html=True,
    )

with col_f1:
    region_options = ["All"] + sorted(raw_df["region"].unique().tolist())
    selected_region = st.selectbox("Region", region_options, index=0)

with col_f2:
    category_options = ["All"] + sorted(raw_df["category"].unique().tolist())
    selected_category = st.selectbox("Product Category", category_options, index=0)

with col_f3:
    month_options = [
        "All", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ]
    selected_month = st.selectbox("Month", month_options, index=0)


def apply_slicers(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    if selected_channel != "All":
        out = out[out["sales_method"] == selected_channel]
    if selected_region != "All":
        out = out[out["region"] == selected_region]
    if selected_category != "All":
        out = out[out["category"] == selected_category]
    if selected_month != "All":
        out = out[out["month_name"] == selected_month]
    return out


filtered_df = apply_slicers(df_current)
filtered_prior = apply_slicers(df_prior)

# ---------------------------------------------------------
# 4. Executive KPI Cards
# ---------------------------------------------------------
kpis = compute_kpis(filtered_df, filtered_prior)


def format_delta(delta_val: float, is_pct_point: bool = False) -> str:
    prefix = "+" if delta_val >= 0 else ""
    css_class = "delta-positive" if delta_val >= 0 else "delta-negative"
    icon = "▲" if delta_val >= 0 else "▼"
    unit = " pts" if is_pct_point else "%"
    return f'<span class="{css_class}">{icon} {prefix}{delta_val:.1f}{unit} vs LY</span>'


c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-title">📈 Total Revenue</div>'
        f'<div class="kpi-value">${kpis["revenue"] / 1e6:.1f}M</div>'
        f'<div class="kpi-delta">{format_delta(kpis["rev_yoy"])}</div></div>',
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-title">💼 Total Profit</div>'
        f'<div class="kpi-value">${kpis["profit"] / 1e6:.1f}M</div>'
        f'<div class="kpi-delta">{format_delta(kpis["prof_yoy"])}</div></div>',
        unsafe_allow_html=True,
    )
with c3:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-title">📦 Units Sold</div>'
        f'<div class="kpi-value">{kpis["units"] / 1e6:.2f}M</div>'
        f'<div class="kpi-delta">{format_delta(kpis["units_yoy"])}</div></div>',
        unsafe_allow_html=True,
    )
with c4:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-title">⭐ Operating Margin</div>'
        f'<div class="kpi-value">{kpis["margin_pct"]:.1f}%</div>'
        f'<div class="kpi-delta">{format_delta(kpis["margin_diff"], is_pct_point=True)}</div></div>',
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------
# 5. Main Page Navigation Tabs
# ---------------------------------------------------------
tab_overview, tab_pricing = st.tabs(["📊 Executive Overview", "🏷️ Pricing Elasticity & Products"])

with tab_overview:
    m_col1, m_col2 = st.columns([1.6, 1.0])
    month_order = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ]

    with m_col1:
        monthly_summary = (
            filtered_df.groupby("month_name")[["total_sales", "operating_profit"]]
            .sum()
            .reindex(month_order)
            .fillna(0)
            .reset_index()
        )
        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=monthly_summary["month_name"],
                y=monthly_summary["total_sales"] / 1e6,
                name="Revenue",
                mode="lines+markers",
                line=dict(color="#F8FAFC", width=3),
                marker=dict(size=7, color="#FFFFFF"),
                fill="tozeroy",
                fillcolor="rgba(248, 250, 252, 0.05)",
            )
        )
        fig_trend.add_trace(
            go.Scatter(
                x=monthly_summary["month_name"],
                y=monthly_summary["operating_profit"] / 1e6,
                name="Profit",
                mode="lines+markers",
                line=dict(color="#64748B", width=2, dash="dot"),
                marker=dict(size=6, color="#94A3B8"),
            )
        )
        fig_trend.update_layout(
            title="<b>Revenue & Profit Trajectory</b>",
            title_font=dict(size=14, color="#FFFFFF"),
            paper_bgcolor="#14161D",
            plot_bgcolor="#14161D",
            margin=dict(l=40, r=20, t=45, b=35),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(color="#94A3B8")),
            xaxis=dict(showgrid=False, color="#64748B", tickfont=dict(color="#94A3B8", size=11)),
            yaxis=dict(showgrid=True, gridcolor="#232733", color="#64748B", ticksuffix="M", tickprefix="$", tickfont=dict(color="#94A3B8", size=11)),
            hovermode="x unified",
        )
        st.plotly_chart(fig_trend, use_container_width=True)

    with m_col2:
        cat_summary = (
            filtered_df.groupby("category")["total_sales"]
            .sum()
            .reset_index()
            .sort_values(by="total_sales", ascending=False)
        )
        fig_donut = go.Figure(
            data=[
                go.Pie(
                    labels=cat_summary["category"],
                    values=cat_summary["total_sales"],
                    hole=0.68,
                    marker=dict(colors=["#F8FAFC", "#64748B", "#334155"]),
                    textinfo="percent",
                    textfont=dict(size=12, color="#0A0A0C"),
                    hoverinfo="label+value+percent",
                )
            ]
        )
        fig_donut.update_layout(
            title="<b>Sales by Product Category</b>",
            title_font=dict(size=14, color="#FFFFFF"),
            paper_bgcolor="#14161D",
            plot_bgcolor="#14161D",
            margin=dict(l=20, r=20, t=45, b=25),
            annotations=[
                dict(
                    text=f"<b>${kpis['revenue'] / 1e6:.1f}M</b><br><span style='font-size:11px;color:#94A3B8'>Total</span>",
                    x=0.5,
                    y=0.5,
                    font_size=15,
                    font_color="#FFFFFF",
                    showarrow=False,
                )
            ],
            legend=dict(orientation="h", yanchor="top", y=-0.08, xanchor="center", x=0.5, font=dict(color="#94A3B8", size=11)),
        )
        st.plotly_chart(fig_donut, use_container_width=True)

    b_col1, b_col2 = st.columns([1.1, 1.4])

    with b_col1:
        state_sales = filtered_df.groupby("state_code")["total_sales"].sum().reset_index()
        fig_map = px.choropleth(
            state_sales,
            locations="state_code",
            locationmode="USA-states",
            color="total_sales",
            scope="usa",
            color_continuous_scale=[[0, "#1A2234"], [0.35, "#2563EB"], [0.75, "#60A5FA"], [1, "#FFFFFF"]],
        )
        fig_map.update_layout(
            title="<b>Sales by Geography</b>",
            title_font=dict(size=14, color="#FFFFFF"),
            paper_bgcolor="#14161D",
            geo=dict(bgcolor="#14161D", lakecolor="#14161D", landcolor="#0F1219", subunitcolor="#232733", showlakes=True, showland=True, showsubunits=True),
            coloraxis_showscale=False,
            margin=dict(l=0, r=0, t=45, b=0),
            height=330,
        )
        st.plotly_chart(fig_map, use_container_width=True)

    with b_col2:
        prod_summary = (
            filtered_df.groupby("product")["total_sales"]
            .sum()
            .reset_index()
            .sort_values(by="total_sales", ascending=True)
        )
        max_prod_sales = (prod_summary["total_sales"].max() / 1e6) * 1.18 if not prod_summary.empty else 1.0

        fig_bar = go.Figure(
            go.Bar(
                x=prod_summary["total_sales"] / 1e6,
                y=prod_summary["product"],
                orientation="h",
                marker=dict(color="#F8FAFC", line=dict(color="#232733", width=1)),
                text=[f"  ${v:.1f}M" for v in (prod_summary["total_sales"] / 1e6)],
                textposition="outside",
                textfont=dict(color="#FFFFFF", size=11, family="Arial"),
            )
        )
        fig_bar.update_layout(
            title="<b>Best-Selling Product Lines (by Revenue)</b>",
            title_font=dict(size=14, color="#FFFFFF"),
            paper_bgcolor="#14161D",
            plot_bgcolor="#14161D",
            margin=dict(l=20, r=80, t=45, b=25),
            height=330,
            xaxis=dict(showgrid=True, gridcolor="#232733", color="#64748B", ticksuffix="M", tickprefix="$", tickfont=dict(color="#94A3B8", size=11), range=[0, max_prod_sales]),
            yaxis=dict(showgrid=False, color="#E2E8F0", tickfont=dict(color="#FFFFFF", size=11)),
        )
        st.plotly_chart(fig_bar, use_container_width=True)

with tab_pricing:
    st.markdown(
        """
        <div style="background-color: #14161D; border-left: 4px solid #38BDF8; border-radius: 8px; padding: 14px 18px; margin-bottom: 20px;">
            <div style="font-weight: 700; color: #FFFFFF; font-size: 0.95rem; margin-bottom: 2px;">💡 Pricing Strategy Insight: The $50 – $70 Sweet Spot</div>
            <div style="color: #94A3B8; font-size: 0.84rem; line-height: 1.4;">
                The <b>Premium tier ($50–$70)</b> is the primary margin engine, driving <b>41.1% of all revenue ($49.4M)</b> at the highest profit margin of <b>29.5%</b>. In contrast, pricing above $70 experiences steep volume drop-off with compressed margins (26.4%).
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    perf_table = summarize_price_tiers(filtered_df)
    tc1, tc2, tc3, tc4 = st.columns(4)
    tier_cols = [tc1, tc2, tc3, tc4]
    tier_accent = ["#64748B", "#38BDF8", "#10B981", "#A855F7"]

    for i, row in perf_table.iterrows():
        with tier_cols[i]:
            st.markdown(
                f"""
                <div style="background-color: #14161D; border: 1px solid #232733; border-top: 3px solid {tier_accent[i]}; border-radius: 10px; padding: 14px 16px; margin-bottom: 18px;">
                    <div style="font-size: 0.78rem; font-weight: 700; color: #94A3B8; text-transform: uppercase;">{row['tier']}</div>
                    <div style="font-size: 1.6rem; font-weight: 800; color: #FFFFFF; margin: 4px 0;">${row['Revenue_$M']}M</div>
                    <div style="font-size: 0.80rem; color: #CBD5E1; display: flex; justify-content: space-between; margin-top: 6px;">
                        <span>Units: <b>{int(row['Units_Sold']):,}</b></span>
                        <span style="color: {tier_accent[i]}; font-weight: 700;">{row['Margin_%']}% Margin</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # Interactive Discount Break-Even Simulator
    st.markdown("### 🧮 Promotional Discount Break-Even Simulator")
    sim_col1, sim_col2 = st.columns([1.0, 1.5])
    with sim_col1:
        sim_tier = st.selectbox(
            "Target Price Tier",
            options=perf_table["tier"].tolist(),
            index=2,  # Default: Premium ($50-$70)
        )
        discount_pct = st.slider(
            "Proposed Price Change (%)",
            min_value=-30,
            max_value=20,
            value=-10,
            step=1,
        )
        tier_row = perf_table[perf_table["tier"] == sim_tier].iloc[0]
        tier_subset = filtered_df[filtered_df["price_tier"] == sim_tier]
        ped_stats = estimate_log_log_elasticity(tier_subset)
        sim_result = simulate_discount_impact(
            baseline_revenue=float(tier_row["Total_Revenue"]),
            baseline_margin_pct=float(tier_row["Margin_%"]),
            price_change_pct=float(discount_pct),
            ped_beta=ped_stats["ped"],
        )

    with sim_col2:
        sc1, sc2, sc3 = st.columns(3)
        sc1.metric(
            "Break-Even Volume Lift",
            f"{sim_result['breakeven_volume_lift_pct']:+.1f}%",
            help="Minimum unit volume lift required to keep Operating Profit unchanged.",
        )
        sc2.metric(
            "Model Predicted Lift",
            f"{sim_result['expected_volume_lift_pct']:+.1f}%",
            delta=f"PED β = {ped_stats['ped']:.2f}",
        )
        sc3.metric(
            "Net Operating Profit Impact",
            f"${sim_result['profit_delta'] / 1e6:+.2f}M",
            delta="Profit Accretive" if sim_result["is_accretive"] else "Margin Destructive",
            delta_color="normal" if sim_result["is_accretive"] else "inverse",
        )

    st.markdown("---")

    # Side-by-Side Analytics Charts
    c_chart1, c_chart2 = st.columns([1.5, 1.0])

    with c_chart1:
        rng = np.random.default_rng(42)
        scatter_data = filtered_df.copy()
        scatter_data["price_jittered"] = scatter_data["price_per_unit"] + rng.normal(
            0, 0.45, len(scatter_data)
        )

        fig_scatter = px.scatter(
            scatter_data,
            x="price_jittered",
            y="units_sold",
            color="product",
            size="total_sales",
            hover_name="product",
            hover_data={
                "price_jittered": False,
                "price_per_unit": ":$.2f",
                "units_sold": ":,",
                "total_sales": ":$,.0f",
                "sales_method": True,
            },
            labels={"price_jittered": "Unit Price ($)", "units_sold": "Units Sold per Transaction"},
            color_discrete_sequence=["#F8FAFC", "#38BDF8", "#F59E0B", "#10B981", "#A855F7", "#EC4899"],
        )
        fig_scatter.update_layout(
            title="<b>Price Elasticity & Transaction Size Distribution</b>",
            title_font=dict(size=14, color="#FFFFFF"),
            paper_bgcolor="#14161D",
            plot_bgcolor="#14161D",
            font=dict(color="#94A3B8"),
            margin=dict(l=40, r=20, t=45, b=35),
            height=370,
            xaxis=dict(showgrid=True, gridcolor="#232733", tickprefix="$", color="#64748B"),
            yaxis=dict(showgrid=True, gridcolor="#232733", color="#64748B"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(size=10)),
        )
        st.plotly_chart(fig_scatter, use_container_width=True)

    with c_chart2:
        prod_perf = (
            filtered_df.groupby("product")
            .agg(
                avg_price=("price_per_unit", "mean"),
                total_profit=("operating_profit", "sum"),
                rev=("total_sales", "sum"),
            )
            .reset_index()
        )
        prod_perf["margin"] = np.where(
            prod_perf["rev"] > 0, (prod_perf["total_profit"] / prod_perf["rev"]) * 100.0, 0.0
        )

        fig_bubble = px.scatter(
            prod_perf,
            x="avg_price",
            y="margin",
            size="rev",
            color="product",
            text="product",
            color_discrete_sequence=["#F8FAFC", "#38BDF8", "#F59E0B", "#10B981", "#A855F7", "#EC4899"],
        )
        fig_bubble.update_traces(textposition="top center", textfont=dict(size=9, color="#CBD5E1"))
        fig_bubble.update_layout(
            title="<b>Product Margin % vs Average Price</b>",
            title_font=dict(size=14, color="#FFFFFF"),
            paper_bgcolor="#14161D",
            plot_bgcolor="#14161D",
            showlegend=False,
            margin=dict(l=40, r=20, t=45, b=35),
            height=370,
            xaxis=dict(showgrid=True, gridcolor="#232733", tickprefix="$", color="#64748B"),
            yaxis=dict(showgrid=True, gridcolor="#232733", ticksuffix="%", color="#64748B"),
        )
        st.plotly_chart(fig_bubble, use_container_width=True)

    # Within-Segment Elasticity Table (Controls for Channel x Category mix bias)
    st.markdown("### 📐 Within-Segment Price Elasticity (`Sales Channel × Product Category`)")
    if not filtered_df.empty:
        seg_table = compute_segment_elasticities(filtered_df, group_cols=["sales_method", "category"])
        st.dataframe(seg_table, use_container_width=True, hide_index=True)