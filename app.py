"""
E-Commerce Review Sentiment Dashboard
Streamlit + Plotly — dark theme
4 tabs: Sentiment Overview | Aspect Analysis | Rating Intelligence | Review Explorer
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

from src.db_utils import get_db_connection

load_dotenv()

# ============================================================================ #
# Page config — must be first Streamlit call
# ============================================================================ #
st.set_page_config(
    page_title="E-Commerce Review Sentiment",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================================ #
# Global dark theme CSS
# ============================================================================ #
DARK_CSS = """
<style>
/* ── Global background ── */
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    background-color: #0e1117 !important;
    color: #fafafa !important;
}
[data-testid="stSidebar"] {
    background-color: #161b22 !important;
}
/* ── Metric cards ── */
[data-testid="metric-container"] {
    background: #1c2128;
    border: 1px solid #30363d;
    border-radius: 8px;
    padding: 12px 16px;
}
/* ── Tab bar ── */
[data-testid="stTabs"] > div:first-child button {
    color: #8b949e;
    font-weight: 500;
}
[data-testid="stTabs"] > div:first-child button[aria-selected="true"] {
    color: #58a6ff;
    border-bottom: 2px solid #58a6ff;
}
/* ── Dataframe ── */
[data-testid="stDataFrame"] {
    border: 1px solid #30363d;
    border-radius: 6px;
    overflow: hidden;
}
/* ── Select boxes ── */
[data-testid="stSelectbox"] > div { border-radius: 6px; }
/* ── Divider ── */
hr { border-color: #30363d !important; }
/* ── Authenticity badges ── */
.badge-genuine   { background:#1f6b3b; color:#56d364; padding:2px 8px; border-radius:12px; font-size:0.78rem; }
.badge-suspicious{ background:#6b1f1f; color:#f85149; padding:2px 8px; border-radius:12px; font-size:0.78rem; }
.badge-unverified{ background:#3b3b1f; color:#e3b341; padding:2px 8px; border-radius:12px; font-size:0.78rem; }
/* ── Section headers ── */
.section-header {
    color: #58a6ff;
    font-size: 1.05rem;
    font-weight: 600;
    margin-top: 1.5rem;
    margin-bottom: 0.5rem;
    border-bottom: 1px solid #30363d;
    padding-bottom: 4px;
}
</style>
"""
st.markdown(DARK_CSS, unsafe_allow_html=True)

# ============================================================================ #
# Plotly dark template
# ============================================================================ #
PLOTLY_TEMPLATE = "plotly_dark"
CATEGORY_COLORS = {
    "Smartphones": "#58a6ff",
    "Laptops": "#3fb950",
    "Tvs": "#d2a8ff",
    "Home Appliances": "#ffa657",
}
SENTIMENT_COLORS = {
    "Positive": "#3fb950",
    "Neutral": "#e3b341",
    "Negative": "#f85149",
}
ASPECT_COLORS = {
    "price": "#58a6ff",
    "quality": "#3fb950",
    "delivery": "#d2a8ff",
    "service": "#ffa657",
}


# ============================================================================ #
# Database layer
# ============================================================================ #
def _query(sql: str, params=None) -> pd.DataFrame:
    """Execute SQL and return DataFrame. Returns empty DF on error."""
    try:
        conn = get_db_connection()
        df = pd.read_sql_query(sql, conn, params=params)
        conn.close()
        return df
    except Exception as exc:
        st.warning(f"Query error: {exc}")
        return pd.DataFrame()


# ---- Mart queries ---------------------------------------------------------- #

@st.cache_data(ttl=300)
def load_category_sentiment() -> pd.DataFrame:
    return _query("""
        SELECT category, total_reviews, avg_star_rating,
               avg_sentiment_score, positive_count, neutral_count, negative_count,
               positive_pct, neutral_pct, negative_pct,
               five_star, four_star, three_star, two_star, one_star
        FROM marts.mart_category_sentiment
        ORDER BY category
    """)


@st.cache_data(ttl=300)
def load_aspect_breakdown() -> pd.DataFrame:
    return _query("""
        SELECT category, aspect, total_mentions,
               positive_count, neutral_count, negative_count,
               positive_pct, neutral_pct, negative_pct, avg_confidence
        FROM marts.mart_aspect_breakdown
        ORDER BY category, aspect
    """)


@st.cache_data(ttl=300)
def load_rating_accuracy() -> pd.DataFrame:
    return _query("""
        SELECT category, total_reviews, avg_actual_rating, avg_predicted_rating,
               avg_abs_delta, avg_delta, positive_text_low_star,
               negative_text_high_star, high_delta_count, within_1_star_pct
        FROM marts.mart_rating_accuracy
        ORDER BY category
    """)


@st.cache_data(ttl=300)
def load_authenticity_report() -> pd.DataFrame:
    return _query("""
        SELECT category, total_reviews, genuine_count, suspicious_count,
               unverified_count, suspicious_pct, genuine_pct,
               avg_authenticity_score, avg_word_count, verified_purchase_count
        FROM marts.mart_authenticity_report
        ORDER BY suspicious_pct DESC
    """)


@st.cache_data(ttl=300)
def load_daily_volume() -> pd.DataFrame:
    return _query("""
        SELECT review_date, category, review_count, avg_star_rating,
               avg_sentiment_score, positive_count, neutral_count, negative_count,
               rolling_7d_avg_rating
        FROM marts.mart_daily_volume
        ORDER BY review_date ASC, category
    """)


@st.cache_data(ttl=300)
def load_enriched_reviews() -> pd.DataFrame:
    return _query("""
        SELECT
            r.id AS review_id,
            r.product_name, r.category, r.review_text,
            r.star_rating, r.reviewer_name, r.review_date,
            r.verified_purchase, r.helpful_votes,
            s.overall_label, s.overall_score, s.predicted_rating, s.rating_delta,
            a.authenticity_flag, a.authenticity_score, a.word_count,
            asp_price.sentiment_label   AS price_sentiment,
            asp_quality.sentiment_label AS quality_sentiment,
            asp_del.sentiment_label     AS delivery_sentiment,
            asp_svc.sentiment_label     AS service_sentiment
        FROM raw_reviews r
        LEFT JOIN raw_sentiment s ON s.review_id = r.id
        LEFT JOIN raw_authenticity a ON a.review_id = r.id
        LEFT JOIN raw_aspect_sentiment asp_price
            ON asp_price.review_id = r.id AND asp_price.aspect = 'price'
        LEFT JOIN raw_aspect_sentiment asp_quality
            ON asp_quality.review_id = r.id AND asp_quality.aspect = 'quality'
        LEFT JOIN raw_aspect_sentiment asp_del
            ON asp_del.review_id = r.id AND asp_del.aspect = 'delivery'
        LEFT JOIN raw_aspect_sentiment asp_svc
            ON asp_svc.review_id = r.id AND asp_svc.aspect = 'service'
        ORDER BY r.id DESC
        LIMIT 2000
    """)


@st.cache_data(ttl=300)
def load_all_reviews_for_scatter() -> pd.DataFrame:
    return _query("""
        SELECT r.product_name, r.category, r.star_rating,
               s.predicted_rating, s.rating_delta, s.overall_label, s.overall_score
        FROM raw_reviews r
        JOIN raw_sentiment s ON s.review_id = r.id
        WHERE s.predicted_rating IS NOT NULL
    """)


@st.cache_data(ttl=300)
def load_top_bottom_products() -> pd.DataFrame:
    return _query("""
        SELECT product_name, category,
               COUNT(*) AS review_count,
               ROUND(AVG(star_rating)::NUMERIC, 2) AS avg_rating,
               ROUND(AVG(s.overall_score)::NUMERIC, 4) AS avg_sentiment
        FROM raw_reviews r
        LEFT JOIN raw_sentiment s ON s.review_id = r.id
        GROUP BY product_name, category
        HAVING COUNT(*) >= 3
        ORDER BY avg_rating DESC
    """)


# ============================================================================ #
# Helper: empty state
# ============================================================================ #
def _no_data_warning(section: str):
    st.info(
        f"No data available for **{section}**. "
        "Run the Airflow DAG to populate the pipeline.",
        icon="",
    )


# ============================================================================ #
# Header
# ============================================================================ #
st.title(" E-Commerce Review Sentiment Pipeline")
st.markdown(
    "Real-time NLP analysis of Jumia Kenya product reviews — "
    "sentiment, aspect breakdown, rating prediction, and authenticity scoring.",
    unsafe_allow_html=False,
)
st.markdown("---")

# ============================================================================ #
# Sidebar — global filters & refresh
# ============================================================================ #
with st.sidebar:
    st.header("Controls")
    if st.button("Refresh Data", type="primary"):
        st.cache_data.clear()
        st.rerun()

    st.markdown("---")
    st.subheader("Pipeline Status")

    # Quick row counts — single query for all 4 tables
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    (SELECT COUNT(*) FROM raw_reviews)          AS n_reviews,
                    (SELECT COUNT(*) FROM raw_sentiment)        AS n_sentiment,
                    (SELECT COUNT(*) FROM raw_aspect_sentiment) AS n_aspect,
                    (SELECT COUNT(*) FROM raw_authenticity)     AS n_auth
            """)
            row = cur.fetchone()
        conn.close()
        st.metric("Raw Reviews", f"{row[0]:,}")
        st.metric("Sentiment Processed", f"{row[1]:,}")
        st.metric("Aspect Rows", f"{row[2]:,}")
        st.metric("Authenticity Scored", f"{row[3]:,}")
    except Exception:
        st.warning("DB not connected")

    st.markdown("---")
    st.caption("Stack: Jumia → requests/BS4 → HuggingFace NLP → PostgreSQL → dbt → Streamlit")


# ============================================================================ #
# Executive Summary Banner — global KPI cards (always visible, above tabs)
# ============================================================================ #
_banner_cat_df = load_category_sentiment()

if _banner_cat_df.empty:
    st.info(
        "No reviews yet — run the Airflow DAG to scrape Jumia reviews.",
        icon="ℹ️",
    )
else:
    _total_reviews = int(_banner_cat_df["total_reviews"].sum())
    _overall_positive_pct = (
        _banner_cat_df["positive_count"].sum()
        / _banner_cat_df["total_reviews"].sum()
        * 100
    )
    _most_reviewed_cat = _banner_cat_df.loc[
        _banner_cat_df["total_reviews"].idxmax(), "category"
    ]
    _avg_rating = float(_banner_cat_df["avg_star_rating"].mean())

    _b1, _b2, _b3, _b4 = st.columns(4)
    with _b1:
        st.metric("Total Reviews Scraped", f"{_total_reviews:,}")
    with _b2:
        st.metric("Overall Positive %", f"{_overall_positive_pct:.1f}%")
    with _b3:
        st.metric("Most Reviewed Category", _most_reviewed_cat)
    with _b4:
        st.metric("Avg Rating", f"{_avg_rating:.2f} / 5")

    st.markdown("---")

# ============================================================================ #
# Tabs
# ============================================================================ #
tab1, tab2, tab3, tab4 = st.tabs([
    " Sentiment Overview",
    " Aspect Analysis",
    " Rating Intelligence",
    " Review Explorer",
])


# ============================================================================ #
# TAB 1: Sentiment Overview
# ============================================================================ #
with tab1:
    st.subheader("Overall Sentiment Analysis")

    cat_df = load_category_sentiment()
    daily_df = load_daily_volume()
    top_df = load_top_bottom_products()

    if cat_df.empty:
        _no_data_warning("Sentiment Overview")
    else:
        # ── Top KPIs ──────────────────────────────────────────────────────── #
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total Reviews", f"{cat_df['total_reviews'].sum():,}")
        with col2:
            avg_pos = cat_df['positive_pct'].mean()
            st.metric("Avg Positive %", f"{avg_pos:.1f}%")
        with col3:
            avg_neg = cat_df['negative_pct'].mean()
            st.metric("Avg Negative %", f"{avg_neg:.1f}%")
        with col4:
            avg_rating = cat_df['avg_star_rating'].mean()
            st.metric("Avg Star Rating", f"{avg_rating:.2f} / 5")

        st.markdown("---")

        # ── Sentiment donut charts per category ────────────────────────────── #
        st.markdown('<p class="section-header">Sentiment Distribution by Category</p>', unsafe_allow_html=True)
        donut_cols = st.columns(len(cat_df))
        for idx, row in cat_df.iterrows():
            with donut_cols[idx % len(donut_cols)]:
                values = [row["positive_count"], row["neutral_count"], row["negative_count"]]
                labels = ["Positive", "Neutral", "Negative"]
                fig = go.Figure(go.Pie(
                    values=values,
                    labels=labels,
                    hole=0.55,
                    marker_colors=[
                        SENTIMENT_COLORS["Positive"],
                        SENTIMENT_COLORS["Neutral"],
                        SENTIMENT_COLORS["Negative"],
                    ],
                    textinfo="percent",
                    hovertemplate="%{label}: %{value} reviews<extra></extra>",
                ))
                fig.update_layout(
                    template=PLOTLY_TEMPLATE,
                    title=dict(text=row["category"], x=0.5, font=dict(size=13)),
                    margin=dict(t=40, b=10, l=10, r=10),
                    height=260,
                    showlegend=False,
                    annotations=[dict(
                        text=f"{row['avg_star_rating']}<br>stars",
                        x=0.5, y=0.5,
                        font_size=14,
                        showarrow=False,
                    )],
                )
                st.plotly_chart(fig, use_container_width=True)

        # ── Sentiment score over time ─────────────────────────────────────── #
        if not daily_df.empty:
            st.markdown('<p class="section-header">Sentiment Score Trend Over Time</p>', unsafe_allow_html=True)
            daily_df["review_date"] = pd.to_datetime(daily_df["review_date"])

            fig_trend = px.line(
                daily_df,
                x="review_date",
                y="avg_sentiment_score",
                color="category",
                color_discrete_map=CATEGORY_COLORS,
                template=PLOTLY_TEMPLATE,
                labels={"avg_sentiment_score": "Avg Sentiment Score", "review_date": "Date"},
                markers=True,
            )
            fig_trend.update_layout(
                height=350,
                legend_title="Category",
                hovermode="x unified",
            )
            st.plotly_chart(fig_trend, use_container_width=True)

            # ── Rolling 7d avg rating ────────────────────────────────────── #
            st.markdown('<p class="section-header">7-Day Rolling Average Star Rating</p>', unsafe_allow_html=True)
            fig_roll = px.line(
                daily_df,
                x="review_date",
                y="rolling_7d_avg_rating",
                color="category",
                color_discrete_map=CATEGORY_COLORS,
                template=PLOTLY_TEMPLATE,
                labels={"rolling_7d_avg_rating": "Rolling Avg Rating", "review_date": "Date"},
            )
            fig_roll.update_layout(height=320, hovermode="x unified")
            st.plotly_chart(fig_roll, use_container_width=True)

        # ── Top/Bottom products ───────────────────────────────────────────── #
        if not top_df.empty:
            st.markdown('<p class="section-header">Top Rated Products (≥3 reviews)</p>', unsafe_allow_html=True)
            col_top, col_bot = st.columns(2)
            with col_top:
                st.markdown("**Highest Rated**")
                top5 = top_df.nlargest(10, "avg_rating")[
                    ["product_name", "category", "review_count", "avg_rating"]
                ]
                st.dataframe(top5, use_container_width=True, hide_index=True)
            with col_bot:
                st.markdown("**Lowest Rated**")
                bot5 = top_df.nsmallest(10, "avg_rating")[
                    ["product_name", "category", "review_count", "avg_rating"]
                ]
                st.dataframe(bot5, use_container_width=True, hide_index=True)

        # ── Rating distribution stacked bar ──────────────────────────────── #
        st.markdown('<p class="section-header">Star Rating Distribution by Category</p>', unsafe_allow_html=True)
        _star_label = {"five_star": "5 Star", "four_star": "4 Star", "three_star": "3 Star",
                       "two_star": "2 Star", "one_star": "1 Star"}
        rating_df = cat_df.melt(
            id_vars=["category"],
            value_vars=list(_star_label.keys()),
            var_name="col_name",
            value_name="count",
        )
        rating_df["stars"] = rating_df["col_name"].map(_star_label)
        rating_df = rating_df.drop(columns="col_name")
        if not rating_df.empty:
            fig_rating = px.bar(
                rating_df,
                x="category",
                y="count",
                color="stars",
                barmode="stack",
                template=PLOTLY_TEMPLATE,
                color_discrete_sequence=["#3fb950", "#58a6ff", "#e3b341", "#ffa657", "#f85149"],
                labels={"count": "Review Count", "category": "Category"},
            )
            fig_rating.update_layout(height=350, legend_title="Rating")
            st.plotly_chart(fig_rating, use_container_width=True)


# ============================================================================ #
# TAB 2: Aspect Analysis
# ============================================================================ #
with tab2:
    st.subheader("Aspect-Based Sentiment Analysis")

    asp_df = load_aspect_breakdown()

    if asp_df.empty:
        _no_data_warning("Aspect Analysis")
    else:
        categories = asp_df["category"].unique().tolist()
        aspects = ["price", "quality", "delivery", "service"]

        # ── Heatmap: category × aspect (positive %) ────────────────────────── #
        st.markdown('<p class="section-header">Positive Sentiment Heatmap (Category × Aspect)</p>', unsafe_allow_html=True)

        pivot = asp_df.pivot_table(
            index="category", columns="aspect", values="positive_pct", aggfunc="mean"
        )
        # Reorder columns to consistent aspect order
        pivot = pivot.reindex(columns=[a for a in aspects if a in pivot.columns])

        # Replace NaN with None so Plotly renders empty cells cleanly
        _pivot_values = pivot.values.tolist()
        _pivot_text = [
            [f"{v:.1f}%" if v is not None and v == v else "" for v in row]
            for row in _pivot_values
        ]

        fig_heat = go.Figure(go.Heatmap(
            z=_pivot_values,
            x=pivot.columns.tolist(),
            y=pivot.index.tolist(),
            colorscale="RdYlGn",
            zmin=0, zmax=100,
            text=_pivot_text,
            texttemplate="%{text}",
            colorbar=dict(title=dict(text="Positive %")),
            hovertemplate="Category: %{y}<br>Aspect: %{x}<br>Positive: %{z:.1f}%<extra></extra>",
        ))
        fig_heat.update_layout(
            template=PLOTLY_TEMPLATE,
            height=380,
            xaxis_title="Aspect",
            yaxis_title="Category",
        )
        st.plotly_chart(fig_heat, use_container_width=True)

        # ── Category selector → grouped bar breakdown ─────────────────────── #
        st.markdown('<p class="section-header">Aspect Breakdown for Selected Category</p>', unsafe_allow_html=True)
        sel_cat = st.selectbox("Select category", categories, key="asp_cat_select")
        cat_asp = asp_df[asp_df["category"] == sel_cat]

        if cat_asp.empty:
            st.info(f"No aspect data available for **{sel_cat}**.")
        else:
            bar_df = cat_asp.melt(
                id_vars=["aspect"],
                value_vars=["positive_pct", "neutral_pct", "negative_pct"],
                var_name="sentiment",
                value_name="pct",
            )
            bar_df["aspect"] = bar_df["aspect"].str.capitalize()
            bar_df["sentiment"] = bar_df["sentiment"].str.replace("_pct", "", regex=False).str.capitalize()

            fig_bar = px.bar(
                bar_df,
                x="aspect",
                y="pct",
                color="sentiment",
                barmode="group",
                template=PLOTLY_TEMPLATE,
                color_discrete_map={
                    "Positive": SENTIMENT_COLORS["Positive"],
                    "Neutral": SENTIMENT_COLORS["Neutral"],
                    "Negative": SENTIMENT_COLORS["Negative"],
                },
                labels={"pct": "Percentage (%)", "aspect": "Aspect", "sentiment": "Sentiment"},
                title=f"Aspect Sentiment Breakdown — {sel_cat}",
            )
            fig_bar.update_layout(height=380, legend_title="Sentiment")
            st.plotly_chart(fig_bar, use_container_width=True)

        # ── Most complained vs most praised ──────────────────────────────── #
        st.markdown("---")
        col_praise, col_complain = st.columns(2)

        with col_praise:
            st.markdown('<p class="section-header">Most Praised Aspects</p>', unsafe_allow_html=True)
            praised = (
                asp_df.groupby("aspect")["positive_pct"]
                .mean()
                .reset_index()
                .sort_values("positive_pct", ascending=False)
            )
            fig_praise = px.bar(
                praised,
                x="aspect",
                y="positive_pct",
                template=PLOTLY_TEMPLATE,
                color="aspect",
                color_discrete_map=ASPECT_COLORS,
                labels={"positive_pct": "Avg Positive %", "aspect": "Aspect"},
            )
            fig_praise.update_layout(height=300, showlegend=False)
            st.plotly_chart(fig_praise, use_container_width=True)

        with col_complain:
            st.markdown('<p class="section-header">Most Complained About Aspects</p>', unsafe_allow_html=True)
            complained = (
                asp_df.groupby("aspect")["negative_pct"]
                .mean()
                .reset_index()
                .sort_values("negative_pct", ascending=False)
            )
            fig_complain = px.bar(
                complained,
                x="aspect",
                y="negative_pct",
                template=PLOTLY_TEMPLATE,
                color="aspect",
                color_discrete_map=ASPECT_COLORS,
                labels={"negative_pct": "Avg Negative %", "aspect": "Aspect"},
            )
            fig_complain.update_layout(height=300, showlegend=False)
            st.plotly_chart(fig_complain, use_container_width=True)

        # ── Confidence scores per aspect ──────────────────────────────────── #
        st.markdown('<p class="section-header">Model Confidence by Aspect</p>', unsafe_allow_html=True)
        conf_by_aspect = asp_df.groupby("aspect")["avg_confidence"].mean().reset_index()
        fig_conf = px.bar(
            conf_by_aspect,
            x="aspect",
            y="avg_confidence",
            color="aspect",
            color_discrete_map=ASPECT_COLORS,
            template=PLOTLY_TEMPLATE,
            labels={"avg_confidence": "Avg Confidence", "aspect": "Aspect"},
        )
        fig_conf.update_layout(height=280, showlegend=False)
        fig_conf.update_yaxes(range=[0, 1])
        st.plotly_chart(fig_conf, use_container_width=True)


# ============================================================================ #
# TAB 3: Rating Intelligence
# ============================================================================ #
with tab3:
    st.subheader("Rating Intelligence — Predicted vs Actual")

    acc_df = load_rating_accuracy()
    scatter_df = load_all_reviews_for_scatter()

    if acc_df.empty:
        _no_data_warning("Rating Intelligence")
    else:
        # ── KPIs ─────────────────────────────────────────────────────────── #
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Avg Abs Delta", f"{acc_df['avg_abs_delta'].mean():.2f} stars")
        with col2:
            within1 = acc_df["within_1_star_pct"].mean()
            st.metric("Within 1 Star", f"{within1:.1f}%")
        with col3:
            contradictions = int(
                acc_df["positive_text_low_star"].sum() + acc_df["negative_text_high_star"].sum()
            )
            st.metric("Contradictions", f"{contradictions}")
        with col4:
            high_delta = int(acc_df["high_delta_count"].sum())
            st.metric("High Delta (>2)", f"{high_delta}")

        st.markdown("---")

        # ── Scatter: predicted vs actual ──────────────────────────────────── #
        st.markdown('<p class="section-header">Predicted vs Actual Star Rating</p>', unsafe_allow_html=True)
        if not scatter_df.empty:
            fig_scatter = px.scatter(
                scatter_df,
                x="star_rating",
                y="predicted_rating",
                color="category",
                color_discrete_map=CATEGORY_COLORS,
                template=PLOTLY_TEMPLATE,
                labels={
                    "star_rating": "Actual Star Rating",
                    "predicted_rating": "Predicted Rating (NLP)",
                    "category": "Category",
                },
                opacity=0.65,
                hover_data=["product_name", "overall_label"],
            )
            # Perfect prediction line
            fig_scatter.add_shape(
                type="line",
                x0=1, y0=1, x1=5, y1=5,
                line=dict(color="#58a6ff", dash="dash", width=1.5),
            )
            fig_scatter.update_layout(height=420, legend_title="Category")
            st.plotly_chart(fig_scatter, use_container_width=True)
            st.caption("Dashed line = perfect prediction. Points above the line: text predicted higher than actual star rating.")

        # ── Delta distribution histogram ──────────────────────────────────── #
        st.markdown('<p class="section-header">Rating Delta Distribution (Actual − Predicted)</p>', unsafe_allow_html=True)
        if not scatter_df.empty:
            fig_hist = px.histogram(
                scatter_df,
                x="rating_delta",
                color="category",
                barmode="overlay",
                template=PLOTLY_TEMPLATE,
                color_discrete_map=CATEGORY_COLORS,
                nbins=30,
                opacity=0.7,
                labels={"rating_delta": "Rating Delta (Actual − Predicted)", "count": "Count"},
            )
            fig_hist.add_vline(x=0, line_dash="dash", line_color="#58a6ff", annotation_text="Zero delta")
            fig_hist.update_layout(height=350, legend_title="Category")
            st.plotly_chart(fig_hist, use_container_width=True)

        # ── Per-category accuracy table ───────────────────────────────────── #
        st.markdown('<p class="section-header">Rating Accuracy by Category</p>', unsafe_allow_html=True)
        acc_display = acc_df[[
            "category", "total_reviews", "avg_actual_rating", "avg_predicted_rating",
            "avg_abs_delta", "within_1_star_pct",
            "positive_text_low_star", "negative_text_high_star",
        ]].copy()
        acc_display.columns = [
            "Category", "Reviews", "Avg Actual", "Avg Predicted",
            "Avg |Delta|", "Within 1 Star %",
            "Pos Text / Low Star", "Neg Text / High Star",
        ]
        st.dataframe(acc_display, use_container_width=True, hide_index=True)

        # ── Contradiction products table ──────────────────────────────────── #
        st.markdown('<p class="section-header">Suspicious Reviews — Sentiment Contradicts Star Rating</p>', unsafe_allow_html=True)
        if not scatter_df.empty:
            contradictions_df = scatter_df[
                ((scatter_df["overall_label"] == "Positive") & (scatter_df["star_rating"] <= 2))
                | ((scatter_df["overall_label"] == "Negative") & (scatter_df["star_rating"] >= 4))
            ].copy()
            if not contradictions_df.empty:
                contradictions_df["contradiction_type"] = np.where(
                    contradictions_df["overall_label"] == "Positive",
                    "Positive text, Low star",
                    "Negative text, High star",
                )
                st.dataframe(
                    contradictions_df[["product_name", "category", "star_rating",
                                        "predicted_rating", "overall_label", "contradiction_type"]]
                    .rename(columns={
                        "product_name": "Product",
                        "category": "Category",
                        "star_rating": "Stars",
                        "predicted_rating": "Predicted",
                        "overall_label": "Sentiment",
                        "contradiction_type": "Contradiction",
                    }),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.success("No contradictory reviews detected.")


# ============================================================================ #
# TAB 4: Review Explorer
# ============================================================================ #
with tab4:
    st.subheader("Review Explorer")

    enriched_df = load_enriched_reviews()

    if enriched_df.empty:
        _no_data_warning("Review Explorer")
    else:
        # ── Filters ──────────────────────────────────────────────────────── #
        st.markdown('<p class="section-header">Filters</p>', unsafe_allow_html=True)
        filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4)

        with filter_col1:
            all_cats = ["All"] + sorted(enriched_df["category"].dropna().unique().tolist())
            sel_category = st.selectbox("Category", all_cats, key="exp_cat")

        with filter_col2:
            all_sentiments = ["All", "Positive", "Neutral", "Negative"]
            sel_sentiment = st.selectbox("Overall Sentiment", all_sentiments, key="exp_sent")

        with filter_col3:
            all_flags = ["All", "genuine", "suspicious", "unverified"]
            sel_flag = st.selectbox("Authenticity Flag", all_flags, key="exp_flag")

        with filter_col4:
            star_range = st.slider("Star Rating", 1, 5, (1, 5), key="exp_stars")

        # Keyword search
        keyword = st.text_input(
            "Search keyword in review text",
            placeholder="e.g. battery, shipping, screen...",
            key="exp_keyword",
        )

        # ── Apply filters ─────────────────────────────────────────────────── #
        filtered = enriched_df.copy()

        if sel_category != "All":
            filtered = filtered[filtered["category"] == sel_category]
        if sel_sentiment != "All":
            filtered = filtered[filtered["overall_label"] == sel_sentiment]
        if sel_flag != "All":
            filtered = filtered[filtered["authenticity_flag"] == sel_flag]

        filtered = filtered[
            (filtered["star_rating"] >= star_range[0]) &
            (filtered["star_rating"] <= star_range[1])
        ]

        if keyword:
            filtered = filtered[
                filtered["review_text"].str.contains(keyword, case=False, na=False)
            ]

        st.markdown(f"**{len(filtered):,}** reviews match your filters.")

        # ── Reviews display ───────────────────────────────────────────────── #
        if not filtered.empty:
            # Summary metrics for filtered set
            m1, m2, m3, m4 = st.columns(4)
            with m1:
                st.metric("Filtered Reviews", f"{len(filtered):,}")
            with m2:
                st.metric("Avg Star Rating", f"{filtered['star_rating'].mean():.2f}")
            with m3:
                pos_pct = 100 * (filtered["overall_label"] == "Positive").sum() / len(filtered)
                st.metric("Positive %", f"{pos_pct:.1f}%")
            with m4:
                susp_pct = 100 * (filtered["authenticity_flag"] == "suspicious").sum() / len(filtered)
                st.metric("Suspicious %", f"{susp_pct:.1f}%")

            st.markdown("---")

            # Aspect sentiment distribution for filtered reviews
            st.markdown('<p class="section-header">Aspect Sentiment (Filtered Reviews)</p>', unsafe_allow_html=True)
            asp_cols = st.columns(4)
            for i, asp in enumerate(["price", "quality", "delivery", "service"]):
                col_name = f"{asp}_sentiment"
                if col_name in filtered.columns:
                    with asp_cols[i]:
                        asp_counts = filtered[col_name].value_counts()
                        total = asp_counts.sum()
                        if total > 0:
                            fig_mini = go.Figure(go.Pie(
                                values=asp_counts.values,
                                labels=asp_counts.index,
                                hole=0.45,
                                marker_colors=[SENTIMENT_COLORS.get(l.capitalize(), "#8b949e") for l in asp_counts.index],
                                textinfo="percent",
                                showlegend=False,
                            ))
                            fig_mini.update_layout(
                                template=PLOTLY_TEMPLATE,
                                title=dict(text=asp.capitalize(), x=0.5, font=dict(size=12)),
                                height=200,
                                margin=dict(t=35, b=5, l=5, r=5),
                            )
                            st.plotly_chart(fig_mini, use_container_width=True)

            st.markdown("---")

            # Main review table with authenticity badges
            st.markdown('<p class="section-header">Review Table</p>', unsafe_allow_html=True)

            # Build display DataFrame
            display_df = filtered[[
                "product_name", "category", "star_rating", "overall_label",
                "authenticity_flag", "authenticity_score", "word_count",
                "price_sentiment", "quality_sentiment", "delivery_sentiment",
                "service_sentiment", "reviewer_name", "review_date", "verified_purchase",
                "review_text",
            ]].copy()

            # Format columns
            display_df["star_rating"] = display_df["star_rating"].apply(
                lambda x: "★" * int(x) if pd.notna(x) else ""
            )
            display_df["authenticity_score"] = display_df["authenticity_score"].apply(
                lambda x: f"{x:.2f}" if pd.notna(x) else "N/A"
            )
            display_df["verified_purchase"] = display_df["verified_purchase"].apply(
                lambda x: "Yes" if x else "No"
            )

            display_df.columns = [
                "Product", "Category", "Stars", "Sentiment",
                "Auth Flag", "Auth Score", "Words",
                "Price", "Quality", "Delivery", "Service",
                "Reviewer", "Date", "Verified",
                "Review Text",
            ]

            st.dataframe(
                display_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Review Text": st.column_config.TextColumn(width="large"),
                    "Product": st.column_config.TextColumn(width="medium"),
                    "Auth Flag": st.column_config.TextColumn(width="small"),
                    "Stars": st.column_config.TextColumn(width="small"),
                    "Sentiment": st.column_config.TextColumn(width="small"),
                },
                height=520,
            )

            # ── Export filtered reviews ──────────────────────────────────── #
            csv = display_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Download Filtered Reviews (CSV)",
                data=csv,
                file_name="filtered_reviews.csv",
                mime="text/csv",
            )

        else:
            st.info("No reviews match the selected filters.")


# ============================================================================ #
# Footer
# ============================================================================ #
st.markdown("---")
st.markdown(
    "<small style='color:#8b949e;'>E-Commerce Review Sentiment Pipeline "
    "| Jumia Kenya | HuggingFace NLP | PostgreSQL + dbt | Streamlit</small>",
    unsafe_allow_html=True,
)
