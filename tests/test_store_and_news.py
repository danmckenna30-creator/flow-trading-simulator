"""Google Sheets and GNews, tested against stand-ins that behave the same way."""
import json

import pandas as pd
import pytest
import streamlit as st

from terminal import ai, news, signals, store


class FakeTab:
    def __init__(self, rows=()):
        self.rows = [list(map(str, r)) for r in rows]

    def get_all_records(self):
        head, *body = self.rows or [[]]
        return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in body]

    def append_row(self, row):
        self.rows.append(list(map(str, row)))

    def append_rows(self, rows, value_input_option=None):
        self.rows += [list(map(str, r)) for r in rows]

    def update_cell(self, row, col, value):
        self.rows[row - 1][col - 1] = str(value)

    def clear(self):
        self.rows = []


@pytest.fixture
def sheet(monkeypatch):
    tabs = {}

    def tab(name, headers):
        return tabs.setdefault(name, FakeTab([headers]))

    monkeypatch.setattr(store, "available", lambda: True)
    monkeypatch.setattr(store, "_tab", tab)
    st.cache_data.clear()
    yield tabs
    st.cache_data.clear()


def row(i, hours_old):
    when = pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=hours_old)
    return {"id": f"https://x/{i}", "date": when.isoformat(), "source": "Test (UK)", "headline": f"Fed headline {i}",
            "sentiment": 0.1, "relevance": 1, "topic": "policy", "escalate": False, "url": f"https://x/{i}"}


def test_old_headlines_leave_the_live_tab_but_stay_in_the_archive(sheet):
    store.save_news([row(1, 23), row(2, 1)])
    sheet["news"].rows[1][1] = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=30)).isoformat()  # time passes
    store.save_news([row(2, 1), row(3, 0)])
    assert set(store.load_news()["headline"]) == {"Fed headline 2", "Fed headline 3"}
    assert [r["headline"] for r in sheet["news_archive"].get_all_records()] == ["Fed headline 1", "Fed headline 2", "Fed headline 3"]


def test_analysis_and_status_round_trip(sheet):
    assert store.load_analysis() is None and store.last_checked() is None
    store.save_analysis({"macro_theme": "rates", "market_impact": "neutral"})
    store.save_last_checked()
    store.save_last_checked()
    assert store.load_analysis()["macro_theme"] == "rates" and pd.notna(store.load_analysis()["saved_at"])
    assert (pd.Timestamp.now(tz="UTC") - store.last_checked()).total_seconds() < 60
    assert len(sheet["app_status"].rows) == 2


def test_users_only_see_their_own_data(sheet):
    store.save_user("dan", "trade_ideas", [{"id": 1}])
    store.save_user("sam", "trade_ideas", [{"id": 2}])
    store.save_user("dan", "trade_ideas", [{"id": 3}])
    assert store.load_user("dan") == {"trade_ideas": [{"id": 3}]}
    assert store.load_user("sam") == {"trade_ideas": [{"id": 2}]}


def test_a_broken_sheet_never_crashes_a_page(monkeypatch):
    st.cache_data.clear()

    def broken(*a):
        raise ConnectionError("secret-looking details")

    monkeypatch.setattr(store, "available", lambda: True)
    monkeypatch.setattr(store, "_tab", broken)
    assert store.load_news().empty and store.load_analysis() is None and store.load_user("dan") is None
    store.save_news([row(1, 0)])


def test_refresh_scores_saves_and_summarises(sheet, monkeypatch):
    titles = ["Fed holds rates as inflation cools", "Oil climbs as OPEC cuts output", "Gilts rally after CPI", "Local bakery wins award"]

    class Reply:
        def raise_for_status(self): pass
        def json(self): return {"articles": [{"title": t, "publishedAt": pd.Timestamp.now(tz="UTC").isoformat(),
                                              "url": f"https://n/{t[:5]}", "source": {"name": "Wire"}} for t in titles]}

    seen = {}
    monkeypatch.setattr(ai, "_secret", lambda name, default="": "key")
    monkeypatch.setattr(news.requests, "get", lambda *a, **k: Reply())
    monkeypatch.setattr(news.time, "sleep", lambda s: None)
    monkeypatch.setattr(ai, "ask", lambda prompt, *a, **k: seen.update(prompt=prompt) or {"macro_theme": "rates"})
    assert news.refresh() == 4  # the same story from three regions counts once
    assert "bakery" not in seen["prompt"] and "Fed holds" in seen["prompt"]
    assert len(store.load_news()) == 3 and store.load_analysis()["headline_count"] == 3


def test_news_search_falls_back_to_the_business_feed(monkeypatch):
    asked = []

    class Reply:
        def raise_for_status(self): pass
        def json(self): return {"articles": [{"title": "Fed holds rates"}]}

    def get(url, **k):
        asked.append(url.split("/")[-1])
        if url.endswith("search"):
            raise ConnectionError
        return Reply()

    monkeypatch.setattr(news.requests, "get", get)
    monkeypatch.setattr(news.time, "sleep", lambda s: None)
    assert news._articles("gb", 5, "key") == [{"title": "Fed holds rates"}] and asked == ["search", "top-headlines"]
    assert len(news.SEARCH) <= 200


def test_ai_limits(monkeypatch):
    st.cache_resource.clear()
    state = {}
    monkeypatch.setattr(ai.st, "session_state", state)
    for _ in range(ai.GUEST_LIMIT):
        ai._spend()
    with pytest.raises(ai.Unavailable):
        ai._spend()
    state.clear()
    ai._usage()["calls"] = ai.DAILY_LIMIT
    with pytest.raises(ai.Unavailable):
        ai._spend()
    st.cache_resource.clear()


def test_content_files_are_valid():
    from terminal.feeds import DATA
    from terminal.signals import THEMES
    practice = json.loads((DATA / "practice.json").read_text(encoding="utf-8"))
    assert set(json.loads((DATA / "themes.json").read_text(encoding="utf-8"))) == set(THEMES)
    assert sum(len(q) for levels in practice["questions"].values() for q in levels.values()) == 90


def test_place_names_and_everyday_stories_are_not_market_news():
    for off_topic in ("Election 2027: Who's running for school boards in Sterling, Rock Falls?",
                      "Dog pound reopens after refurbishment", "Festive jobs for teenagers"):
        assert signals.relevance(off_topic) == 0, off_topic
    for market in ("Sterling slips as traders bet on cuts", "Pound falls to two-month low", "Bank of England holds rates",
                   "Gold hits record", "US jobs growth beats forecasts"):
        assert signals.relevance(market) > 0, market
    assert len(news.SEARCH) <= 200
