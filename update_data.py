import os
import re
import time
import datetime
from urllib.parse import quote

import requests
import pandas as pd
import feedparser

DATA = "data_collection"
os.makedirs(DATA, exist_ok=True)

INCLUDE_QUERIES = [
    "generative AI children",
    "ChatGPT children learning",
    "AI chatbot toddlers",
    "large language model child safety",
    "AI companion adolescents",
]
NEWS_QUERIES = [
    '"generative AI" children',
    '"AI chatbot" children',
    '"ChatGPT" kids',
    '"AI toys" children',
    '"AI companion" teens',
]
EXCLUDE_WORDS = ["cancer", "tumor", "surgery", "radiology"]
START_DATE = "2020-01-01"
COLS = ["source", "title", "abstract", "date", "doi", "citations", "query"]

CATEGORIES = {
    "learning_education": ["learning", "education", "school", "student", "teacher", "classroom", "tutor"],
    "language_literacy": ["language development", "language acquisition", "vocabulary", "reading", "literacy", "speech", "bilingual"],
    "child_safety": ["safety", "harm", "abuse", "exploitation", "protect", "inappropriate"],
    "privacy_data": ["privacy", "personal data", "data protection", "gdpr", "surveillance"],
    "mental_health": ["mental health", "anxiety", "depression", "wellbeing", "loneliness", "emotional"],
    "ai_companions_toys": ["companion", "ai toy", "smart toy", "social robot", "voice assistant"],
    "cognitive_dependency": ["cognitive", "critical thinking", "overreliance", "dependence", "creativity"],
    "regulation_policy": ["regulation", "policy", "law", "guideline", "ai act", "ban"],
}


def log(msg):
    print(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def get_json(url, params, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=60)
            if r.status_code == 200:
                return r.json()
            log(f"  HTTP {r.status_code}")
        except Exception as e:
            log(f"  error: {e}")
        time.sleep(5 * (i + 1))
    return None


def rebuild_abstract(inv):
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def clean_html(s):
    return re.sub(r"<[^>]+>", " ", s or "").strip()


# ---------------- collect ----------------
def collect_openalex():
    rows = []
    for q in INCLUDE_QUERIES:
        for page in [1, 2, 3]:
            data = get_json("https://api.openalex.org/works", {
                "search": q,
                "filter": f"from_publication_date:{START_DATE},is_oa:true",
                "per-page": 100,
                "page": page,
            })
            if not data:
                continue
            for p in data.get("results", []):
                rows.append({
                    "source": "openalex", "title": p.get("title"),
                    "abstract": rebuild_abstract(p.get("abstract_inverted_index")),
                    "date": p.get("publication_date"), "doi": p.get("doi"),
                    "citations": p.get("cited_by_count"), "query": q,
                })
    log(f"OpenAlex: {len(rows)} items")
    return pd.DataFrame(rows, columns=COLS)


def collect_crossref():
    rows = []
    for q in INCLUDE_QUERIES:
        data = get_json("https://api.crossref.org/works", {
            "query": q, "filter": f"from-pub-date:{START_DATE}", "rows": 100,
            "select": "title,DOI,abstract,issued,is-referenced-by-count",
        })
        if not data:
            continue
        for p in data["message"]["items"]:
            parts = (p.get("issued", {}).get("date-parts") or [[None]])[0]
            year = parts[0] if parts else None
            month = parts[1] if len(parts) > 1 and parts[1] else 1
            rows.append({
                "source": "crossref", "title": (p.get("title") or [""])[0],
                "abstract": clean_html(p.get("abstract")),
                "date": f"{year}-{month:02d}-01" if year else None,
                "doi": p.get("DOI"), "citations": p.get("is-referenced-by-count"), "query": q,
            })
    log(f"Crossref: {len(rows)} items")
    return pd.DataFrame(rows, columns=COLS)


def collect_news():
    rows = []
    for q in NEWS_QUERIES:
        url = f"https://news.google.com/rss/search?q={quote(q + ' when:1y')}&hl=en&gl=US&ceid=US:en"
        feed = feedparser.parse(url)
        for e in feed.entries:
            rows.append({
                "source": "news_rss", "title": e.get("title"), "abstract": "",
                "date": e.get("published"), "doi": e.get("link"),
                "citations": None, "query": q,
            })
        time.sleep(2)
    df = pd.DataFrame(rows, columns=COLS)
    df["date"] = pd.to_datetime(df["date"], errors="coerce", utc=True).dt.strftime("%Y-%m-%d")
    log(f"News RSS: {len(df)} items")
    return df


# ---------------- clean ----------------
def clean(df):
    df = df.copy()
    text = (df["title"].fillna("") + " " + df["abstract"].fillna("")).str.lower()
    df = df[~text.str.contains("|".join(EXCLUDE_WORDS))]
    df = df[df["title"].notna() & (df["title"] != "")].copy()
    df["doi_clean"] = (
        df["doi"].fillna(df["title"]).astype(str).str.lower()
        .str.replace("https://doi.org/", "", regex=False)
        .str.replace("http://doi.org/", "", regex=False).str.strip()
    )
    df["title_clean"] = df["title"].str.lower().str.replace(r"[^a-z0-9 ]", "", regex=True).str.strip()
    df = df.drop_duplicates("doi_clean").drop_duplicates("title_clean")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df[df["date"] >= START_DATE].copy()
    df["month"] = df["date"].dt.to_period("M").astype(str)
    return df


def add_categories(df):
    text = (df["title"].fillna("") + " " + df["abstract"].fillna("")).str.lower()
    text = text.str.replace(
        r"large language models?|machine learning|deep learning|reinforcement learning|federated learning",
        " ", regex=True)
    for cat, words in CATEGORIES.items():
        pattern = r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b"
        df[cat] = text.str.contains(pattern, regex=True)
    return df


# ---------------- main ----------------
def main():
    log("=== Update started ===")
    new = pd.concat([collect_openalex(), collect_crossref(), collect_news()], ignore_index=True)

    path = f"{DATA}/all_sources.csv"
    old = pd.read_csv(path)[COLS] if os.path.exists(path) else pd.DataFrame(columns=COLS)
    n_old = len(clean(old)) if len(old) else 0

    df = clean(pd.concat([old, new], ignore_index=True))   # old rows first, so history is kept
    added = len(df) - n_old
    log(f"Total items: {len(df)} (new this run: {added})")

    save = df[COLS].copy()
    save["date"] = save["date"].dt.strftime("%Y-%m-%d")
    save.to_csv(path, index=False)

    df = add_categories(df)
    cats = list(CATEGORIES)

    # academic scores
    academic = df[df["source"].isin(["openalex", "crossref"])].copy()
    cutoff = academic["date"].max() - pd.DateOffset(months=2)
    academic = academic[academic["date"] <= cutoff]
    recent_start = cutoff - pd.DateOffset(months=6)
    earlier_start = cutoff - pd.DateOffset(months=12)
    recent_all = (academic["date"] > recent_start).sum()
    earlier_all = ((academic["date"] > earlier_start) & (academic["date"] <= recent_start)).sum()

    rows = []
    for cat in cats:
        sub = academic[academic[cat]]
        r = (sub["date"] > recent_start).sum()
        e = ((sub["date"] > earlier_start) & (sub["date"] <= recent_start)).sum()
        sr, se = r / max(recent_all, 1), e / max(earlier_all, 1)
        rows.append({
            "category": cat, "total": len(sub), "earlier_6m": e, "recent_6m": r,
            "share_earlier_%": round(se * 100, 1), "share_recent_%": round(sr * 100, 1),
            "growth": round((sr + 0.001) / (se + 0.001), 2),
        })
    scores = pd.DataFrame(rows)
    scores["weak_signal"] = (scores["growth"] >= 1.3) & (scores["total"] <= scores["total"].median())

    # news scores
    news = df[df["source"] == "news_rss"]
    latest_n = news["date"].max()
    split = latest_n - pd.DateOffset(months=6)
    start = latest_n - pd.DateOffset(months=12)
    recent_n = news[news["date"] > split]
    earlier_n = news[(news["date"] > start) & (news["date"] <= split)]
    nrows = []
    for cat in cats:
        e, r = earlier_n[cat].sum(), recent_n[cat].sum()
        nrows.append({
            "category": cat, "news_earlier_6m": e, "news_recent_6m": r,
            "news_share_earlier_%": round(e / max(len(earlier_n), 1) * 100, 1),
            "news_share_recent_%": round(r / max(len(recent_n), 1) * 100, 1),
        })
    dash = scores.merge(pd.DataFrame(nrows), on="category")
    dash["news_agrees"] = dash["news_share_recent_%"] > dash["news_share_earlier_%"]

    # save files for the dashboard
    monthly = academic.groupby("month")[cats].sum()
    monthly = monthly[monthly.index >= "2023-01"]
    items = df[["source", "title", "date", "doi"] + cats].copy()
    items["date"] = items["date"].dt.strftime("%Y-%m-%d")

    dash.to_csv(f"{DATA}/dashboard_scores.csv", index=False)
    monthly.to_csv(f"{DATA}/monthly.csv")
    items.to_csv(f"{DATA}/classified.csv", index=False)

    # run history
    hist = pd.DataFrame([{
        "run_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total_items": len(df), "new_items": added,
        "academic": int(df["source"].isin(["openalex", "crossref"]).sum()),
        "news": int((df["source"] == "news_rss").sum()),
    }])
    hp = f"{DATA}/run_history.csv"
    hist.to_csv(hp, mode="a", header=not os.path.exists(hp), index=False)
    log("=== Update finished ===")


if __name__ == "__main__":
    main()
