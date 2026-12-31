"""The front page: the order of the sections, and the dropdown."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from terminal import feeds, front_box, gauges, live, morning_box, store

ROOT = Path(__file__).resolve().parents[1]
DAYS = pd.bdate_range(end="2026-12-29", periods=800)


def curve(days, slope):
    return pd.DataFrame({"2Y": 4.0, "10Y": 4.0 + np.linspace(1, slope, len(days)), "30Y": 5.5}, days)


UK, US = curve(DAYS[:-8], .5), curve(DAYS, .2)


def test_each_line_runs_to_its_own_last_day():
    got = gauges.lines(gauges.GAUGES["2s10s"], UK, US)
    assert got["UK"].index[-1] == DAYS[-9] and got["US"].index[-1] == DAYS[-1]                    # the UK being late doesn't stop the US
    assert got["US"].index[0] > DAYS[-1] - pd.DateOffset(years=2) and gauges.heading(gauges.GAUGES["2s10s"], got) == "2s10s: UK 50bp, US 20bp"
    assert "The US is low, below its level on 100% of days" in gauges.reading(got) and "(29 December)" in gauges.reading(got)
    both = gauges.lines(gauges.GAUGES["UK minus US 10-year"], UK, US)["UK minus US"]
    assert both.index[-1] == DAYS[-9]                                                              # a gap needs both on the same day


def test_high_low_and_middle():
    up = pd.Series(range(100), DAYS[:100])
    assert gauges.place(up).startswith("high") and gauges.place(up[::-1]).startswith("low") and "middle" in gauges.place(pd.Series([1, 3, 2]))
    assert "middle" in gauges.place(pd.Series([1.0] * 50))                                         # flat isn't high or low
    assert gauges.number(gauges.GAUGES["2s10s"], -.2) == "0bp" and gauges.number(gauges.GAUGES["US credit conditions"], -.05) == "-0.05"


@pytest.mark.parametrize("name", list(gauges.GAUGES))
def test_every_choice_has_a_chart_or_says_it_isnt_loading(name):
    g = gauges.GAUGES[name]
    assert gauges.lines(g, UK, US, pd.Series(range(800), DAYS)) and g.means.endswith(".") and g.unit in ("%", "bp", "")
    assert bool(gauges.lines(g, UK, US, None)) != bool(g.fred)


def test_nothing_that_cant_be_republished():
    assert not [g for g in gauges.GAUGES.values() if g.fred.startswith(("BAML", "BAA", "AAA"))]


def test_a_failed_line_keeps_the_last_good_one(monkeypatch):
    st.cache_data.clear(), st.cache_resource.clear()
    monkeypatch.setattr(feeds, "fred", lambda ids, since: pd.DataFrame({ids[0]: [1.0, 2.0]}, DAYS[-2:]))
    assert live.fred_line("T10YIE").iloc[-1] == 2
    monkeypatch.setattr(feeds, "fred", lambda *a: 1 / 0)
    st.cache_data.clear()
    assert live.fred_line("T10YIE").iloc[-1] == 2 and live.fred_line("DFII10") is None
    st.cache_data.clear(), st.cache_resource.clear()


@pytest.fixture
def page(monkeypatch):
    st.cache_data.clear(), st.cache_resource.clear()
    prices = pd.DataFrame({"S&P 500": np.linspace(100, 120, 800), "Gold": np.linspace(50, 60, 800)}, DAYS)
    forwards = pd.DataFrame([[4.0] * 60] * 2, DAYS[-10:-8], columns=range(1, 61))
    monkeypatch.setattr(live, "everything", lambda: (prices, {n: "Test" for n in prices}, UK, US, forwards, pd.Series([3.99], DAYS[-1:])))
    monkeypatch.setattr(live, "contracts", lambda: {})
    monkeypatch.setattr(live, "podcasts", lambda: {})
    monkeypatch.setattr(live, "fred_line", lambda code: pd.Series(np.linspace(1, 3, 800), DAYS))
    monkeypatch.setattr(morning_box, "show", lambda: st.markdown("THE BRIEF"))
    saved = {}
    monkeypatch.setattr(store, "save_user", lambda user, key, value: saved.update({key: (user, value)}) or True)
    yield saved
    st.cache_data.clear(), st.cache_resource.clear()


def show(**state):
    app = AppTest.from_file(str(ROOT / "views" / "overview.py"), default_timeout=60)
    for k, v in state.items():
        app.session_state[k] = v
    app.run()
    assert not app.exception, app.exception[0].value
    return app


def words(app):
    return " ".join(m.value for m in app.markdown)


def in_order(text, *parts):
    at = [text.index(p) for p in parts]
    return at == sorted(at)


def test_markets_then_news_then_sonia_then_the_dropdown_then_podcasts(page):
    assert in_order(words(show(username="dan")), "Tap a market", "THE BRIEF", "Swaps put SONIA", "2s10s: UK", "Podcasts")
    guest = words(show())
    assert "THE BRIEF" not in guest and in_order(guest, "Tap a market", "Swaps put SONIA", "2s10s: UK", "Podcasts")


def test_your_pick_is_saved_and_comes_back(page):
    app = show(username="dan")
    app.selectbox(key="front_pick").set_value("US real yield").run()
    assert not app.exception and "US real yield: 3.00%" in words(app) and page["front_gauge"] == ("dan", "US real yield")
    assert "US real yield: 3.00%" in words(show(username="dan", front_gauge="US real yield"))
    assert "2s10s: UK" in words(show(username="dan", front_gauge="one that was taken out"))
    page.clear()
    show().selectbox(key="front_pick").set_value("10s30s").run()
    assert not page                                                                                 # a guest has nowhere to save it
