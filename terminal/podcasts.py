"""The latest episode of three market podcasts, from their public feeds. Plain Python, no Streamlit.

Only the title, date, length and the start of the notes are used, as a podcast app would show them. The feeds also carry transcripts.
Bloomberg's says no to any computer analysis of its podcast, so nothing here goes to the AI.
"""
from __future__ import annotations

import html
import logging
import re
import xml.etree.ElementTree as ElementTree
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

log = logging.getLogger(__name__)
SPOTIFY = "https://open.spotify.com/show/"
SHOWS = [
    {"name": "Bloomberg Daybreak Europe", "about": "The morning's main stories, most weekdays by 7am",
     "feed": "https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/c1b39a51-1327-40f8-ae83-af80014e0b5c/8a433f03-1a96-430e-a3d0-af80014e0b7d/podcast.rss", "spotify": SPOTIFY + "2OkpUUTl7dafPaS0DP0p5Q"},
    {"name": "Thoughts on the Market", "about": "Morgan Stanley, about five minutes on one idea",
     "feed": "https://rss.art19.com/thoughts-on-the-market", "spotify": SPOTIFY + "5cOfqdkomvzyhPTR7n6KFa"},
    {"name": "The Markets", "about": "Goldman Sachs traders and sales on the week",
     "feed": "https://feeds.megaphone.fm/GLD9322922848", "spotify": SPOTIFY + "4QYK5hxHNeXnevtUTsn5a7"},
]
DURATION = "{http://www.itunes.com/dtds/podcast-1.0.dtd}duration"
SHORT = 260


def minutes(text: str | None) -> int | None:
    """Lengths come as seconds, or as 1:02:03."""
    try:
        total = 0
        for part in str(text).split(":"):
            total = total * 60 + int(part)
        return max(round(total / 60), 1) if total else None
    except ValueError:
        return None


def opening(notes: str) -> str:
    """The start of the notes, without the greeting, the transcript or the small print."""
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", notes or ""))).strip()
    text = re.split(r"-{3,} ?Transcript|Read more insights from|See omnystudio|Learn more about your ad choices", text)[0]
    text = re.sub(r"^Your morning briefing.*?On today's podcast: ?", "", text).strip()
    if len(text) <= SHORT:
        return text
    return text[:SHORT].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def latest(xml: bytes) -> dict | None:
    """The newest episode in a feed, whatever order they're in."""
    found = []
    for item in ElementTree.fromstring(xml).iter("item"):
        at, title = pd.to_datetime(item.findtext("pubDate"), utc=True, errors="coerce"), (item.findtext("title") or "").strip()
        if title and pd.notna(at):
            found.append({"title": title, "at": at, "minutes": minutes(item.findtext(DURATION)), "notes": opening(item.findtext("description") or "")})
    return max(found, key=lambda e: e["at"]) if found else None


def episodes() -> dict[str, dict]:
    """The newest episode of each show, by name. One that doesn't load is left out."""
    def one(show):
        try:
            r = requests.get(show["feed"], timeout=15, headers={"User-Agent": "MacroFinanceTerminal/1.0"})
            r.raise_for_status()
            return latest(r.content)
        except Exception as e:
            log.warning("Podcast %s failed: %s", show["name"], type(e).__name__)
            return None

    with ThreadPoolExecutor(len(SHOWS)) as pool:
        return {show["name"]: e for show, e in zip(SHOWS, pool.map(one, SHOWS)) if e}
