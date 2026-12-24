"""Every page has to load without an error, with and without working feeds."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from terminal import feeds, flow_lab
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
    st.cache_data.clear(), st.cache_resource.clear()
    up = request.param == "feeds up"

    def down(*a, **k):
        raise ConnectionError

    monkeypatch.setattr(feeds, "time", SimpleNamespace(sleep=lambda s: None))  # no waiting between retries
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
    st.cache_data.clear(), st.cache_resource.clear()


def run(name, **state):
    app = AppTest.from_file(str(ROOT / "views" / name), default_timeout=60)
    for k, v in state.items():
        app.session_state[k] = v
    return app.run()


@pytest.mark.parametrize("page", PAGES)
def test_page_loads(page, world):
    app = run(page)
    assert not app.exception, app.exception[0].value


def test_auction_tracker_shows_closed_and_open_trades(monkeypatch):
    import streamlit as st
    from algo_lab import auction_trade
    from terminal import live
    st.cache_data.clear()
    days = pd.date_range("2026-12-28", "2027-02-05", freq=auction_trade.TRADING_DAY)
    curve = pd.DataFrame({"5Y": 4.8, "10Y": 5 + np.arange(len(days)) / 100}, days)      # up 1bp every day
    monkeypatch.setattr(live, "rates", lambda: (None, curve, None, None))
    monkeypatch.setattr(live, "auction_inputs", lambda: (feeds.fed_funds(), feeds.auction_calendar()["date"]))
    monkeypatch.setattr(feeds.requests, "get", lambda *a, **k: (_ for _ in ()).throw(ConnectionError()))
    app = run("auctions.py")
    assert not app.exception, app.exception[0].value
    shown = " ".join(m.value for m in app.markdown)
    assert "Closed" in shown and "1 closed" in shown and "<b class='up'>Open.</b> Sold at" in shown and "10 Feb 2027" in shown


def test_lab_counts_tries_and_can_be_put_back(monkeypatch):
    import streamlit as st
    st.cache_data.clear(), st.cache_resource.clear()
    monkeypatch.setattr(feeds.requests, "get", lambda *a, **k: (_ for _ in ()).throw(ConnectionError()))
    monkeypatch.setattr(feeds, "yahoo", lambda *a: pd.DataFrame())
    from algo_lab import lab
    tried = lab.IDEAS["Crowd"].tried
    app = run("lab.py")
    text = lambda: " ".join(m.value for m in app.markdown)
    assert not app.exception and "0 by you just now" in text() and str(tried) in text()
    pick = lambda label: next(s for s in app.selectbox if s.label == label)
    app = pick("Wait for, days").set_value(1).run()
    app = pick("Costs").set_value("Double").run()                    # costs aren't a try
    assert not app.exception and "1 by you just now" in text() and str(tried + 1) in text()
    app = button(app, "Put our best version back").click().run()
    assert not app.exception and pick("Wait for, days").value == 21 and "1 by you just now" in text()
    st.cache_resource.clear()


def test_playing_the_crowd_game(monkeypatch):
    from algo_lab import judge
    from terminal import store
    saved = {}
    monkeypatch.setattr(store, "save_user", lambda user, key, value: bool(saved.update({key: list(value)})) or True)
    cases = feeds.crowd_cases()
    app = run("judge.py", username="dan")
    text = lambda: " ".join(m.value for m in app.markdown)
    for k in range(3):
        assert not app.exception and cases[k]["name"] not in text() and cases[k]["day"][:4] + "</" not in text()       # still hidden
        app = button(app, "Lock it in").click().run()
        assert app.error                                             # nothing picked yet
        app.radio[0].set_value(judge.CALLS[k])
        app.selectbox[0].set_value(judge.REASONS[k])
        app = button(app, "Lock it in").click().run()
        assert not app.exception and cases[k]["ticker"] in text() and saved["crowd_calls"][k][:2] == [k, judge.CALLS[k]]
        app = button(app, "Next one").click().run()
    app = run("judge.py", username="dan", crowd_calls=saved["crowd_calls"], judge_view="Scores")
    assert not app.exception and "Computer" in " ".join(m.value for m in app.markdown)


def test_calling_a_live_crowd(monkeypatch):
    from algo_lab import judge
    days = [str(d.date()) for d in pd.bdate_range("2026-08-03", periods=judge.BEFORE + 2)]
    case = {"ticker": "ABC", "name": "ABC Company", "day": days[-2], "days": days, "start": judge.BEFORE, "size": "big", "sector": "Energy",
            "price": [100.0] * len(days), "similar": [100.0] * len(days), "crowd": [1.0] * (judge.BEFORE + 1)}
    monkeypatch.setattr(feeds, "crowd_live", lambda: {"newest": days[-1], "shares": 800, "game": [case], "best": [case]})
    app = run("judge.py", judge_view="Live")
    assert not app.exception and "ABC" in str(app.selectbox[0].options)
    app.radio[0].set_value(judge.AGAINST)
    app.selectbox[1].set_value(judge.REASONS[0])
    app = button(app, "Lock it in").click().run()
    assert not app.exception and app.session_state["live_calls"][0][:2] == [f"ABC {days[-2]}", judge.AGAINST]
    assert "Waiting for the next close" in " ".join(m.value for m in app.markdown) and "Nothing to call" in " ".join(m.value for m in app.markdown)


def test_entry_point_loads(world):
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60).run()
    assert not app.exception, app.exception[0].value


def button(app, label):
    return next(b for b in app.button if b.label == label)


def test_playing_the_simulator():
    app = run("flow.py")
    for _ in range(12):
        send = button(app, "Send this price")
        app = (button(app, "Pass") if send.disabled else send).click().run()
        assert not app.exception, app.exception[0].value
    book = app.session_state["book"]
    assert len(book.log) == 12
    if np.abs(book.position).max() >= 1:
        app = next(s for s in app.selectbox if s.label == "Hedge with").set_value("The same bonds and swaps").run()
        app = button(app, "Hedge all").click().run()
        assert np.abs(app.session_state["book"].position).max() < 1
    app = button(app, "End the day").click().run()
    assert not app.exception and app.session_state["book"].day == 2
    app = button(app, "Start again").click().run()
    assert not app.exception and not app.session_state["book"].log


@pytest.mark.parametrize("question", ["When to hedge", "What to hedge with", "How many dealers", "How to quote"])
def test_flow_lab_answers_every_question(question, monkeypatch):
    import streamlit as st
    st.cache_data.clear()
    monkeypatch.setattr(flow_lab, "draw", lambda m, p, weeks, seed, real=flow_lab.draw: real(m, p, 20, seed))
    app = run("flow_lab.py", lab_question=question)
    assert not app.exception, app.exception[0].value
    st.cache_data.clear()


def test_practice_pages_open_after_signing_in(world):
    guest = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60)
    guest.session_state["username"] = "test"
    app = guest.run()
    assert not app.exception
    account = run("account.py", username="test")
    assert button(account, "Sign out")


def test_signing_in():
    app = AppTest.from_file(str(ROOT / "views" / "account.py"), default_timeout=60)
    app.secrets["users"] = {"tester": "made-up-for-this-test"}
    app = app.run()
    app.text_input[0].set_value("Tester ")
    app.text_input[1].set_value("wrong")
    app = button(app, "Sign in").click().run()
    assert app.error and "username" not in app.session_state
    app.text_input[1].set_value("made-up-for-this-test")
    app = button(app, "Sign in").click().run()
    assert not app.exception and app.session_state["username"] == "tester"
    app = button(app, "Sign out").click().run()
    assert "username" not in app.session_state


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
