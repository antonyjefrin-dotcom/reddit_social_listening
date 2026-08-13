"""Local Streamlit dashboard for Netcore Reddit social listening results.

Reads only from output/analyzed_posts.json — makes no live API calls.
Run with: streamlit run dashboard/app.py
"""
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
ANALYZED_PATH = ROOT / "output" / "analyzed_posts.json"
RAW_PATH = ROOT / "output" / "raw_posts.json"
CREDIT_LOG_PATH = ROOT / "output" / "credit_log.txt"

st.set_page_config(page_title="Netcore Reddit Social Listening", layout="wide", page_icon="🎧")

# --- Dark palette (validated categorical/status/sequential tokens) ---
CATEGORICAL_HUES = [
    "#3987e5",  # blue
    "#d95926",  # orange
    "#199e70",  # aqua
    "#c98500",  # yellow
    "#d55181",  # magenta
    "#008300",  # green
    "#9085e9",  # violet
    "#e66767",  # red
]
STATUS = {
    "good": "#0ca30c",
    "warning": "#fab219",
    "serious": "#ec835a",
    "critical": "#d03b3b",
}
SENTIMENT_COLOR = {
    "positive": STATUS["good"],
    "negative": STATUS["critical"],
    "neutral": "#898781",
}
# sequential blue, dark-mode anchor flipped: brighter/lighter = higher magnitude
RELEVANCE_STEPS = [
    (0, 3, "#184f95"),
    (4, 6, "#2a78d6"),
    (7, 8, "#6da7ec"),
    (9, 10, "#b7d3f6"),
]

KNOWN_CATEGORIES = [
    "personalization", "customer_retention", "email_marketing", "push_notifications",
    "whatsapp_marketing", "omnichannel", "cdp_data", "search_discovery",
    "marketing_automation", "agentic_marketing", "tool_evaluation", "pricing_complaint", "other",
]
CATEGORY_COLOR = {cat: CATEGORICAL_HUES[i % len(CATEGORICAL_HUES)] for i, cat in enumerate(KNOWN_CATEGORIES)}


def inject_css():
    st.markdown(
        """
        <style>
        .stApp { background-color: #0d0d0d; }
        .block-container { padding-top: 2rem; }

        .kpi-row { display: flex; gap: 14px; margin-bottom: 8px; flex-wrap: wrap; }
        .kpi-tile {
            flex: 1; min-width: 160px; background: #1a1a19;
            border: 1px solid rgba(255,255,255,0.10); border-radius: 12px;
            padding: 16px 18px;
        }
        .kpi-label { color: #898781; font-size: 0.8rem; text-transform: uppercase;
            letter-spacing: 0.04em; margin-bottom: 6px; }
        .kpi-value { color: #ffffff; font-size: 1.8rem; font-weight: 700; line-height: 1.1; }
        .kpi-sub { color: #c3c2b7; font-size: 0.78rem; margin-top: 4px; }

        .post-card {
            background: #1a1a19; border: 1px solid rgba(255,255,255,0.10);
            border-radius: 12px; padding: 16px 18px; margin-bottom: 12px;
        }
        .post-title a { color: #ffffff; text-decoration: none; font-weight: 600; font-size: 1.02rem; }
        .post-title a:hover { color: #6da7ec; text-decoration: underline; }
        .post-meta { color: #898781; font-size: 0.82rem; margin: 2px 0 10px 0; }
        .post-summary { color: #c3c2b7; font-size: 0.92rem; margin-bottom: 8px; }
        .post-field { color: #898781; font-size: 0.85rem; margin-top: 4px; }
        .post-field b { color: #c3c2b7; }

        .badge {
            display: inline-flex; align-items: center; gap: 5px;
            padding: 3px 10px; border-radius: 999px; font-size: 0.75rem;
            font-weight: 600; margin-right: 6px; white-space: nowrap;
        }
        .badge-dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; }
        .cat-pill { border-left: 3px solid; padding-left: 8px; }

        .section-header {
            display: flex; align-items: center; gap: 10px; margin: 22px 0 10px 0;
        }
        .section-header .swatch { width: 10px; height: 10px; border-radius: 3px; }
        .section-header h3 { color: #ffffff; margin: 0; }
        .section-count { color: #898781; font-size: 0.85rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def relevance_color(score):
    try:
        score = int(score)
    except (TypeError, ValueError):
        score = 0
    for lo, hi, color in RELEVANCE_STEPS:
        if lo <= score <= hi:
            return color
    return RELEVANCE_STEPS[0][2]


def relevance_badge_html(score):
    color = relevance_color(score)
    return f'<span class="badge" style="background:rgba(255,255,255,0.06); color:{color}; border:1px solid {color}55;">{score}/10 relevance</span>'


def sentiment_badge_html(sentiment):
    color = SENTIMENT_COLOR.get(sentiment, SENTIMENT_COLOR["neutral"])
    return (
        f'<span class="badge" style="background:{color}22; color:{color}; border:1px solid {color}55;">'
        f'<span class="badge-dot" style="background:{color};"></span>{sentiment}</span>'
    )


def category_color(category):
    return CATEGORY_COLOR.get(category, "#898781")


@st.cache_data
def load_posts():
    if not ANALYZED_PATH.exists():
        return []
    with open(ANALYZED_PATH, encoding="utf-8") as f:
        return json.load(f)


@st.cache_data
def load_raw_count():
    if not RAW_PATH.exists():
        return None
    with open(RAW_PATH, encoding="utf-8") as f:
        return len(json.load(f))


@st.cache_data
def load_credit_summary():
    if not CREDIT_LOG_PATH.exists():
        return None
    with open(CREDIT_LOG_PATH, encoding="utf-8") as f:
        lines = [l for l in f if l.strip()]
    return len(lines), len(lines) * 0.002


def valid_analysis(post):
    a = post.get("analysis") or {}
    return a if "error" not in a else None


def render_kpis(all_posts, filtered_posts):
    raw_count = load_raw_count()
    credit_info = load_credit_summary()
    valid = [p for p in filtered_posts if valid_analysis(p)]
    avg_relevance = (
        sum(int(valid_analysis(p).get("relevance_score", 0) or 0) for p in valid) / len(valid)
        if valid else 0
    )

    tiles = []
    if raw_count is not None:
        tiles.append(("Posts Fetched", str(raw_count), "Step 1"))
    tiles.append(("Posts Matched", str(len(all_posts)), "Step 2 keyword/competitor hits"))
    tiles.append(("Shown (filtered)", str(len(filtered_posts)), "after sidebar filters"))
    tiles.append(("Avg Relevance", f"{avg_relevance:.1f}/10", "of filtered posts"))
    if credit_info is not None:
        reads, cost = credit_info
        tiles.append(("Reddit Credits Used", str(reads), f"~${cost:.3f} spent"))

    html = '<div class="kpi-row">'
    for label, value, sub in tiles:
        html += (
            f'<div class="kpi-tile"><div class="kpi-label">{label}</div>'
            f'<div class="kpi-value">{value}</div><div class="kpi-sub">{sub}</div></div>'
        )
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


def main():
    inject_css()
    posts = load_posts()
    st.title("🎧 Netcore Reddit Social Listening — Test Run")

    if not posts:
        st.warning(
            f"No data found at `{ANALYZED_PATH.relative_to(ROOT)}`. "
            "Run `python main.py` first to fetch and analyze posts."
        )
        return

    valid_posts = [p for p in posts if valid_analysis(p)]
    failed_count = len(posts) - len(valid_posts)

    st.sidebar.header("Filters")
    all_subreddits = sorted({p.get("subreddit") or p.get("_subreddit", "unknown") for p in valid_posts})
    selected_subreddits = st.sidebar.multiselect("Subreddit", all_subreddits, default=all_subreddits)
    min_relevance = st.sidebar.slider("Minimum relevance score", 1, 10, 1)

    if failed_count:
        st.sidebar.caption(f"{failed_count} post(s) skipped: Claude response failed to parse as JSON.")

    def matches_filters(post):
        sub = post.get("subreddit") or post.get("_subreddit", "unknown")
        analysis = valid_analysis(post)
        try:
            score = int(analysis.get("relevance_score", 0) or 0) if analysis else 0
        except (TypeError, ValueError):
            score = 0
        return sub in selected_subreddits and score >= min_relevance

    filtered = [p for p in valid_posts if matches_filters(p)]

    render_kpis(valid_posts, filtered)

    tab_pain, tab_competitors = st.tabs(["Pain Points", "Competitor Mentions"])
    with tab_pain:
        render_pain_points(filtered)
    with tab_competitors:
        render_competitor_mentions(filtered)


def render_pain_points(posts):
    if not posts:
        st.info("No posts match the current filters.")
        return

    by_category = defaultdict(list)
    for p in posts:
        analysis = valid_analysis(p)
        by_category[analysis.get("pain_point_category", "other")].append(p)

    ordered_categories = sorted(
        by_category,
        key=lambda c: -max(int(valid_analysis(p).get("relevance_score", 0) or 0) for p in by_category[c]),
    )

    for category in ordered_categories:
        posts_in_cat = sorted(
            by_category[category],
            key=lambda p: int(valid_analysis(p).get("relevance_score", 0) or 0),
            reverse=True,
        )
        color = category_color(category)
        label = category.replace("_", " ").title()
        st.markdown(
            f'<div class="section-header">'
            f'<span class="swatch" style="background:{color};"></span>'
            f'<h3>{label}</h3><span class="section-count">({len(posts_in_cat)})</span></div>',
            unsafe_allow_html=True,
        )

        for p in posts_in_cat:
            analysis = valid_analysis(p)
            sub = p.get("subreddit") or p.get("_subreddit", "unknown")
            title = p.get("title", "(untitled)")
            url = p.get("url", "#")
            upvotes = p.get("upvotes", "?")
            score = analysis.get("relevance_score", "?")
            comps = analysis.get("competitors_mentioned") or []
            solutions = analysis.get("solutions_requested")
            netcore_angle = analysis.get("netcore_angle")

            card = f'<div class="post-card">'
            card += f'<div class="post-title"><a href="{url}" target="_blank">{title}</a></div>'
            card += f'<div class="post-meta">r/{sub} · {upvotes} upvotes</div>'
            card += f'<div style="margin-bottom:10px;">{relevance_badge_html(score)}'
            card += f'<span class="badge cat-pill" style="border-color:{color}; color:{color}; background:{color}18;">{label}</span></div>'
            card += f'<div class="post-summary">{analysis.get("pain_point_summary", "")}</div>'
            if solutions:
                card += f'<div class="post-field"><b>Looking for:</b> {solutions}</div>'
            if netcore_angle and netcore_angle.lower() != "not applicable":
                card += f'<div class="post-field"><b>Netcore angle:</b> {netcore_angle}</div>'
            if comps:
                card += f'<div class="post-field"><b>Competitors mentioned:</b> {", ".join(comps)}</div>'
            card += "</div>"
            st.markdown(card, unsafe_allow_html=True)


def render_competitor_mentions(posts):
    mention_rows = []
    posts_by_competitor = defaultdict(list)

    for p in posts:
        analysis = valid_analysis(p)
        competitors = analysis.get("competitors_mentioned") or []
        sentiments = analysis.get("sentiment_per_competitor") or {}
        for comp in competitors:
            sentiment = sentiments.get(comp, "neutral")
            mention_rows.append({"competitor": comp, "sentiment": sentiment})
            posts_by_competitor[comp].append((p, sentiment))

    if not mention_rows:
        st.info("No competitor mentions in the posts matching the current filters.")
        return

    df = pd.DataFrame(mention_rows)
    summary = (
        df.groupby("competitor")
        .agg(
            mentions=("competitor", "count"),
            positive=("sentiment", lambda s: (s == "positive").sum()),
            negative=("sentiment", lambda s: (s == "negative").sum()),
            neutral=("sentiment", lambda s: (s == "neutral").sum()),
        )
        .sort_values("mentions", ascending=False)
        .reset_index()
    )

    st.dataframe(
        summary,
        use_container_width=True,
        hide_index=True,
        column_config={
            "competitor": "Competitor",
            "mentions": st.column_config.NumberColumn("Mentions"),
            "positive": st.column_config.NumberColumn("Positive"),
            "negative": st.column_config.NumberColumn("Negative"),
            "neutral": st.column_config.NumberColumn("Neutral"),
        },
    )

    st.markdown('<div style="margin: 18px 0 8px 0; color:#898781; font-size:0.85rem;">'
                'Expand a competitor to see the posts mentioning it:</div>', unsafe_allow_html=True)

    for comp in summary["competitor"]:
        related = posts_by_competitor[comp]
        with st.expander(f"{comp}  ·  {len(related)} mention{'s' if len(related) != 1 else ''}"):
            for p, sentiment in related:
                analysis = valid_analysis(p)
                sub = p.get("subreddit") or p.get("_subreddit", "unknown")
                title = p.get("title", "(untitled)")
                url = p.get("url", "#")
                row = f'<div style="margin-bottom:10px;">'
                row += f'<a href="{url}" target="_blank" style="color:#ffffff; font-weight:600; text-decoration:none;">{title}</a>'
                row += f'<div class="post-meta">r/{sub}</div>'
                row += sentiment_badge_html(sentiment)
                row += f'<div class="post-field" style="margin-top:6px;">{analysis.get("pain_point_summary", "")}</div>'
                row += "</div>"
                st.markdown(row, unsafe_allow_html=True)


if __name__ == "__main__":
    main()
