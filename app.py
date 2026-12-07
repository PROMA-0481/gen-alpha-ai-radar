import os

import pandas as pd
import streamlit as st

# ---------- Page setup ----------
st.set_page_config(page_title="Gen Alpha AI Radar", layout="wide")
st.title("Gen Alpha AI Radar")
st.write("Weak signals of generative AI effects on children born after 2018")

# ---------- Load the data ----------
# These files are made by update_data.py (or by my notebook)
scores = pd.read_csv("data_collection/dashboard_scores.csv")
monthly = pd.read_csv("data_collection/monthly.csv", index_col="month")
items = pd.read_csv("data_collection/classified.csv")
categories = list(monthly.columns)

# The daily update does not save raw_growth and signal_type,
# so I calculate them here if they are missing
if "raw_growth" not in scores.columns:
    scores["raw_growth"] = ((scores["recent_6m"] + 1) / (scores["earlier_6m"] + 1)).round(2)

if "signal_type" not in scores.columns:
    median_total = scores["total"].median()

    def classify(row):
        # Share and raw count both grew: a real signal
        if row["growth"] >= 1.3 and row["raw_growth"] >= 1.1:
            if row["total"] > median_total:
                return "strengthening trend"
            return "weak signal (strong evidence)"
        # Only the share grew
        if row["growth"] >= 1.3:
            return "candidate (share only)"
        return "no signal"

    scores["signal_type"] = scores.apply(classify, axis=1)

# ---------- Find out when the data was last updated ----------
# update_data.py writes one line in run_history.csv every time it runs
last_run = None
new_items = None
if os.path.exists("data_collection/run_history.csv"):
    history = pd.read_csv("data_collection/run_history.csv")
    if len(history) > 0:
        last_run = history["run_time"].iloc[-1]
        new_items = int(history["new_items"].iloc[-1])

# ---------- Top numbers ----------
col1, col2, col3 = st.columns(3)

if new_items is not None:
    col1.metric("Total items", len(items), delta=f"+{new_items} new")
else:
    col1.metric("Total items", len(items))

col2.metric("Academic papers", int(items["source"].isin(["openalex", "crossref"]).sum()))
col3.metric("News articles", int((items["source"] == "news_rss").sum()))

if last_run:
    st.caption(f"Last update: {last_run}")

# ---------- 1. Signal table ----------
st.header("1. Signal table")
st.dataframe(
    scores[["category", "signal_type", "total", "earlier_6m", "recent_6m",
            "growth", "raw_growth", "news_agrees"]],
    use_container_width=True,
)

# ---------- 2. Growth by category ----------
st.header("2. Growth by category")
st.bar_chart(scores.set_index("category")["growth"])
st.caption("Growth above 1.3 means the category's share of papers grew by more than 30%.")

# ---------- 3. Papers per month ----------
st.header("3. Papers per month")
chosen = st.multiselect("Choose categories", categories, default=["mental_health", "privacy_data"])
if chosen:
    st.line_chart(monthly[chosen])

# ---------- 4. Browse the items ----------
st.header("4. Browse items")
category = st.selectbox("Category", categories)
source = st.radio("Source", ["all", "openalex", "crossref", "news_rss"], horizontal=True)

view = items[items[category]]
if source != "all":
    view = view[view["source"] == source]

st.write(len(view), "items")
st.dataframe(view[["source", "title", "date", "doi"]], use_container_width=True)

# ---------- Limitations ----------
st.header("Limitations")
st.write(
    "Each query is capped at 300 results (a sample, not the full literature). "
    "The latest 2 months are left out because databases have not indexed them yet. "
    "News covers 1 year, only titles, from Google News RSS. "
    "The counts are small, so the signals are early indications, not proof."
)