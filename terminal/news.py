"""Headlines from GNews, scored with VADER, summarised by the AI."""
from __future__ import annotations

import hashlib
import logging
import time

import pandas as pd
import requests
import streamlit as st

from . import ai, signals, store

log = logging.getLogger(__name__)
REGIONS = [("gb", "UK", 5), ("us", "US", 5), ("de", "Europe", 3)]
GNEWS = "https://gnews.io/api/v4/"
# GNews allows 200 characters. Its general business feed is mostly consumer stories.
SEARCH = ('"interest rates" OR inflation OR "central bank" OR "Bank of England" OR "Federal Reserve" OR gilts OR '
          '"bond yields" OR "oil prices" OR "stock market" OR sterling OR tariffs')
REFRESH_MINUTES = 55  # three requests a run keeps us inside GNews's 100 a day


@st.cache_resource(show_spinner=False)
def _vader():
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    return SentimentIntensityAnalyzer()


@st.cache_resource(show_spinner=False)
def _last_run() -> dict:
    return {"at": 0.0}  # stops two visitors refreshing at the same moment


def score_headline(headline: str) -> dict:
    return {"headline": headline, "sentiment": _vader().polarity_scores(headline)["compound"],
            "relevance": signals.mentions(headline, signals.RELEVANT), "topic": signals.topic(headline)}


def _articles(country: str, count: int, key: str) -> list[dict]:
    """Search for macro stories. If the search fails, use the business feed instead."""
    common = {"lang": "en", "country": country, "max": count, "apikey": key}
    for endpoint, extra in (("search", {"q": SEARCH, "in": "title"}), ("top-headlines", {"category": "business"})):
        try:
            r = requests.get(GNEWS + endpoint, timeout=10, params={**common, **extra})
            r.raise_for_status()
            return r.json().get("articles", [])
        except Exception as e:  # never log the message: it contains the key
            log.warning("GNews %s %s failed: %s", endpoint, country, type(e).__name__)
            time.sleep(1.5)
    return []


def _fetch() -> list[dict]:
    key, rows, seen = ai._secret("GNEWS_API_KEY"), [], set()
    if not key:
        return []
    for i, (country, label, count) in enumerate(REGIONS):
        time.sleep(1.5 if i else 0)  # GNews blocks rapid bursts on the free plan
        for a in _articles(country, count, key):
            title = (a.get("title") or "").strip()
            if title and title.lower()[:80] not in seen:
                seen.add(title.lower()[:80])
                rows.append({**score_headline(title), "escalate": False, "date": a.get("publishedAt", ""),
                             "source": f"{(a.get('source') or {}).get('name', 'Unknown')} ({label})",
                             "url": a.get("url", ""), "id": a.get("url") or hashlib.md5(title.encode()).hexdigest()})
    return rows


def _analyse(headlines: list[str]) -> dict | None:
    prompt = f"""You are a macro analyst. Read these headlines and reply with JSON only, using these keys:
macro_theme: the dominant theme in one to three words
summary: two or three plain sentences saying what happened and why markets care
market_impact: "risk-on", "risk-off" or "neutral"
key_points: three to five short takeaways
Use only what the headlines say. If they are thin or unrelated to markets, say so and use "neutral".

Headlines:
{chr(10).join('- ' + h for h in headlines)}"""
    try:
        return {**ai.ask(prompt, 450, as_json=True, counted=False), "headline_count": len(headlines)}
    except ai.Unavailable:
        return None


def due() -> bool:
    if not (store.available() and ai._secret("GNEWS_API_KEY")):
        return False
    checked = store.last_checked()
    stale = checked is None or pd.Timestamp.now(tz="UTC") - checked > pd.Timedelta(minutes=REFRESH_MINUTES)
    return stale and time.time() - _last_run()["at"] > 300


def refresh() -> int:
    """Fetch, score, save and summarise. Returns how many headlines arrived."""
    _last_run()["at"] = time.time()
    rows = _fetch()
    store.save_news(rows)
    store.save_last_checked()
    useful = sorted((r for r in rows if r["relevance"]), key=lambda r: -r["relevance"])[:10]
    if len(useful) >= 3 and (analysis := _analyse([r["headline"] for r in useful])):
        store.save_analysis(analysis)
    return len(rows)
