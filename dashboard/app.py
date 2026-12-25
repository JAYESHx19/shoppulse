"""ShopPulse BI Dashboard — 5-page Streamlit Analytics App."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Ensure repo root is on sys.path when launched from Streamlit Community Cloud
_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from dashboard.data import (  # noqa: E402
    fetch_category_revenue,
    fetch_customer_cohorts,
    fetch_daily_funnel,
    fetch_daily_revenue,
    fetch_executive_kpis,
    fetch_pipeline_health,
    fetch_top_wishlisted,
    get_warehouse_connection,
)

st.set_page_config(page_title="ShopPulse Analytics", page_icon="🛍️", layout="wide")


def _get_secret(key: str) -> str:
    """Read a secret from Streamlit Cloud secrets or environment variables."""
    if key in st.secrets:
        return str(st.secrets[key])
    return os.getenv(key, "")


@st.cache_resource
def _cached_conn():
    return get_warehouse_connection(
        motherduck_token=_get_secret("MOTHERDUCK_TOKEN"),
        database_url=_get_secret("DATABASE_URL"),
        warehouse_target=_get_secret("WAREHOUSE_TARGET"),
    )


def main() -> None:
    """Render the 5-page ShopPulse BI dashboard."""
    st.sidebar.title("ShopPulse BI")
    page = st.sidebar.radio(
        "Navigate",
        [
            "Executive KPIs",
            "Conversion Funnel",
            "Product & Category Performance",
            "Customer Cohorts & Retention",
            "Pipeline Health",
        ],
    )

    conn = _cached_conn()

    if page == "Executive KPIs":
        st.title("Executive KPIs")
        kpis = fetch_executive_kpis(conn)
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Total Revenue", f"${kpis.total_revenue_usd:,.2f}")
        c2.metric("Paid Orders", f"{kpis.paid_orders:,}")
        c3.metric("Avg Order Value", f"${kpis.avg_order_value_usd:,.2f}")
        c4.metric("Conversion Rate", f"{kpis.conversion_rate_pct:.2f}%")
        c5.metric("Cart Abandonment", f"{kpis.cart_abandonment_pct:.2f}%")

        daily_rev = fetch_daily_revenue(conn)
        fig = px.area(
            daily_rev,
            x="order_date",
            y="revenue_usd",
            title="Daily Paid Revenue (USD)",
            markers=True,
        )
        st.plotly_chart(fig, use_container_width=True)

    elif page == "Conversion Funnel":
        st.title("E-Commerce Conversion Funnel")
        funnel_df = fetch_daily_funnel(conn)
        totals = {
            "Product View": int(funnel_df["sessions_product_view"].sum()),
            "Wishlist Add": int(funnel_df["sessions_wishlist_add"].sum()),
            "Cart Add": int(funnel_df["sessions_cart_add"].sum()),
            "Checkout Start": int(funnel_df["sessions_checkout_start"].sum()),
            "Payment Success": int(funnel_df["sessions_payment_success"].sum()),
        }
        fig_funnel = go.Figure(
            go.Funnel(
                y=list(totals.keys()), x=list(totals.values()), textinfo="value+percent initial"
            )
        )
        fig_funnel.update_layout(title="Overall Session Funnel")
        st.plotly_chart(fig_funnel, use_container_width=True)

        fig_rates = px.line(
            funnel_df,
            x="funnel_date",
            y=["conversion_rate_pct", "cart_abandonment_pct"],
            title="Daily Conversion vs Cart Abandonment (%)",
            markers=True,
        )
        st.plotly_chart(fig_rates, use_container_width=True)

    elif page == "Product & Category Performance":
        st.title("Product & Category Performance")
        cat_df = fetch_category_revenue(conn)
        fig_cat = px.bar(
            cat_df,
            x="category_name",
            y="total_revenue_usd",
            color="category_name",
            title="Paid Revenue by Category (USD)",
            text_auto=".2s",
        )
        st.plotly_chart(fig_cat, use_container_width=True)
        st.subheader("Category Breakdown")
        st.dataframe(cat_df, use_container_width=True)

        st.subheader("Top Wishlisted Products")
        wish_df = fetch_top_wishlisted(conn)
        st.dataframe(wish_df, use_container_width=True)

    elif page == "Customer Cohorts & Retention":
        st.title("Customer Cohorts & 30/60/90-Day Retention")
        cohorts_df = fetch_customer_cohorts(conn)
        st.dataframe(cohorts_df, use_container_width=True)
        fig_coh = px.bar(
            cohorts_df,
            x="cohort_month",
            y=["retention_30d_pct", "retention_60d_pct", "retention_90d_pct"],
            barmode="group",
            title="Cohort Retention (%) by Window",
        )
        st.plotly_chart(fig_coh, use_container_width=True)

    elif page == "Pipeline Health":
        st.title("Pipeline Health & Data Observability")
        health = fetch_pipeline_health(conn)
        st.subheader("Data Freshness")
        st.dataframe(health["freshness"], use_container_width=True)
        st.subheader("Source ↔ Bronze ↔ Gold Reconciliation")
        st.dataframe(health["reconciliation"], use_container_width=True)
        st.subheader("Recent Quality Run Logs")
        st.dataframe(health["run_logs"], use_container_width=True)


if __name__ == "__main__":
    main()
