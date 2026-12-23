"""Every page has to load without an error, with and without working feeds."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from terminal import feeds
from terminal.config import INSTRUMENTS, SECTORS

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted(p.name for p in (ROOT / "views").glob("*.py"))


def walk(names, days=520):
    rng = np.random.default_rng(0)
    index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    return pd.DataFrame(100 * np.cumprod(1 + rng.normal(0, 0.01, (days, len(names))), axis=0), index=index, columns=names)


@pytest.fixture(params=["feeds up", "feeds down"])
def world(request, monkeypatch):
    import streamlit as st
    st.cache_data.clear()
    up = request.param == "feeds up"

    def down(*a, **k):
        raise ConnectionError

    monkeypatch.setattr(feeds.time, "sleep", lambda s: None)
    monkeypatch.setattr(feeds.requests, "get", down)  # yields fall back to stored history
    if up:
        names = [i.name for i in INSTRUMENTS]
        monkeypatch.setattr(feeds, "price_history", lambda *a: (walk(names), {n: "Test" for n in names}))
        monkeypatch.setattr(feeds, "yahoo", lambda t, *a: walk(list(SECTORS) + ["SPY", "RSP"]) if len(t) > 1 else walk(t))
        monkeypatch.setattr(feeds, "yahoo_bars", lambda *a: pd.DataFrame())
    else:
        monkeypatch.setattr(feeds, "yahoo", lambda *a: pd.DataFrame())
        monkeypatch.setattr(feeds, "yahoo_bars", down)
    yield up
    st.cache_data.clear()


def run(name, **state):
    app = AppTest.from_file(str(ROOT / "views" / name), default_timeout=60)
    for k, v in state.items():
        app.session_state[k] = v
    return app.run()


@pytest.mark.parametrize("page", PAGES)
def test_page_loads(page, world):
    app = run(page)
    assert not app.exception, app.exception[0].value


def test_entry_point_loads(world):
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60).run()
    assert not app.exception, app.exception[0].value


def button(app, label):
    return next(b for b in app.button if b.label == label)


def test_playing_the_simulator():
    app = run("flow.py")
    for _ in range(12):
        app = button(app, "Show this quote").click().run()
        assert not app.exception
    app = button(app, "Pass").click().run()
    app = button(app, "End the day").click().run()
    book = app.session_state["book"]
    assert len(book.log) == 13 and book.day == 2
    if book.positions():
        app = button(app, "Hedge all of it").click().run()
        assert not app.session_state["book"].positions()
    app = button(app, "Run the test").click().run()
    assert not app.exception and "test" in app.session_state
    app = button(app, "Start again").click().run()
    assert not app.exception and not app.session_state["book"].log


def test_adding_an_idea(world):
    app = run("ideas.py")
    app.text_area[0].set_value("The market is pricing too many hikes.")
    app = button(app, "Add idea").click().run()
    assert not app.exception and len(app.session_state["trade_ideas"]) == 1


def test_ideas_saved_by_version_one_still_load(world):
    old = {"id": 1, "date": "2026-10-01 09:30", "asset": "Brent Crude", "direction": "BUY", "horizon": "1 Month",
           "entry_price": 80.0, "target": 90.0, "stop": 75.0, "current_price": 81.0, "rationale": "Supply",
           "catalysts": "", "tag": "Commodity", "risk_reward": 2.0, "status": "Open", "pnl_pct": 1.2}
    app = run("ideas.py", trade_ideas=[old, {**old, "id": 2, "status": "✅ Won"}])
    assert not app.exception, app.exception[0].value
