import os
import json
from datetime import datetime

import redis
import pandas as pd
import streamlit as st
import plotly.express as px

# ======================================================
# CONFIG
# ======================================================
st.set_page_config(
    page_title="Flash Sale Control Room",
    layout="wide"
)

REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)

# Auto refresh
st.markdown("<meta http-equiv='refresh' content='60'>", unsafe_allow_html=True)

# ======================================================
# HEADER
# ======================================================
st.title("Flash Sale Control Room — Prevent Stockouts (Daraz 11.11 / 12.12)")
last_refresh = r.get("control:last_refresh_utc")
st.caption(f"🟢 Live | Last refresh (UTC): {last_refresh} | Auto-refresh: 60s")

# ======================================================
# FILTERS
# ======================================================
f1, f2, f3, f4 = st.columns(4)

with f1:
    time_window = st.selectbox(
        "Time Window",
        ["Last 15 min", "Last 30 min", "Last 60 min"]
    )

with f2:
    city_filter = st.selectbox(
        "City",
        ["All", "Karachi", "Lahore", "Islamabad", "Faisalabad"]
    )

with f3:
    warehouse_filter = st.selectbox(
        "Warehouse",
        ["All", "W-KHI-1", "W-LHE-1", "W-ISB-1", "W-FSD-1"]
    )

with f4:
    category_filter = st.selectbox(
        "Category",
        ["All", "Fashion", "Grocery", "Electronics"]
    )

# ======================================================
# LOAD & FILTER ALERTS (SINGLE SOURCE OF TRUTH)
# ======================================================
alerts_raw = r.get("control:alerts_table")
alerts_df = pd.DataFrame(json.loads(alerts_raw)) if alerts_raw else pd.DataFrame()

def apply_filters(df):
    if df.empty:
        return df
    if city_filter != "All":
        df = df[df["city_name"] == city_filter]
    if warehouse_filter != "All":
        df = df[df["warehouse_id"] == warehouse_filter]
    if category_filter != "All":
        df = df[df["category"] == category_filter]
    return df

alerts_df = apply_filters(alerts_df)

# ======================================================
# KPI COMPUTATION (REAL DELTAS)
# ======================================================
orders_now = int(r.get("control:orders_per_min") or 0)

risk_now = alerts_df["product_id"].nunique() if not alerts_df.empty else 0
overload_now = int(r.get("control:warehouse_overloads_count") or 0)

# Compute deltas using risk trend
risk_trend_raw = r.get("control:risk_trend")
risk_trend_df = pd.DataFrame(json.loads(risk_trend_raw)) if risk_trend_raw else pd.DataFrame()

if len(risk_trend_df) >= 2:
    delta_risk = int(risk_trend_df.iloc[-1]["risk_count_proxy"] -
                     risk_trend_df.iloc[-2]["risk_count_proxy"])
else:
    delta_risk = 0

# ======================================================
# KPI ROW
# ======================================================
k1, k2, k3 = st.columns(3)

k1.metric("Orders / Minute", orders_now, "Live")
k2.metric("Current Stockout Risk", risk_now, f"{delta_risk:+}")
k3.metric("Warehouse Overloads", overload_now, "Active")

# ======================================================
# STOCKOUT RISK TREND
# ======================================================
st.markdown("### 📈 Stockout Risk Trend (Per Minute)")

if not risk_trend_df.empty:
    fig = px.line(
        risk_trend_df,
        x="minute_ts",
        y="risk_count_proxy",
        markers=True
    )
    fig.update_layout(
        height=260,
        xaxis_title="Time",
        yaxis_title="Risk Count"
    )
    st.plotly_chart(fig, use_container_width=True)

# ======================================================
# REPLACEMENT CHART (MORE RELEVANT)
# ======================================================
st.markdown("### 🔥 Top Products Driving Stockout Risk (Sell Rate)")

if not alerts_df.empty:
    top_products = (
        alerts_df
        .groupby("product_name", as_index=False)["sell_rate_upm"]
        .mean()
        .sort_values("sell_rate_upm", ascending=False)
        .head(6)
    )

    fig = px.bar(
        top_products,
        x="sell_rate_upm",
        y="product_name",
        orientation="h"
    )
    fig.update_layout(
        height=240,
        xaxis_title="Units Sold / Minute",
        yaxis_title=""
    )
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("No products under stockout risk for selected filters.")

# ======================================================
# STOCKOUT ALERTS TABLE (WIDER)
# ======================================================
st.markdown("### 🚨 Stockout Alerts (Immediate Actions)")

if not alerts_df.empty:
    st.dataframe(alerts_df, use_container_width=True, height=320)
else:
    st.success("No active stockout risks for selected filters.")

# ======================================================
# FOOTER
# ======================================================
st.caption(f"Rendered at {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC")
