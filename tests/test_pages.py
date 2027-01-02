"""Every page has to load without an error, with and without working feeds."""
import json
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
    app = run("lab.py", lab_view="Finished ideas")
    text = lambda: " ".join(m.value for m in app.markdown)
    assert not app.exception and "0 by you just now" in text() and str(tried) in text()
    pick = lambda label: next(s for s in app.selectbox if s.label == label)
    app = pick("Wait for, days").set_value(1).run()
    app = pick("Costs").set_value("Double").run()                    # costs aren't a try
    assert not app.exception and "1 by you just now" in text() and str(tried + 1) in text()
    app = button(app, "Put our best version back").click().run()
    assert not app.exception and pick("Wait for, days").value == 21 and "1 by you just now" in text()
    st.cache_resource.clear()


def test_typing_an_idea(monkeypatch):
    import streamlit as st
    from algo_lab import ask
    from terminal import ai, live, store
    st.cache_resource.clear()
    days, saved = pd.bdate_range("1995-01-02", "2024-12-31"), {}
    rng = np.random.default_rng(1)
    series = {m.name: pd.Series(100 * np.exp(np.cumsum(rng.normal(0, .01, len(days)))), days) for m in ask.MARKETS}
    month = pd.Series(range(len(days)), days).groupby(days.to_period("M")).last()
    gain = np.zeros(len(days))
    gain[np.minimum(month.to_numpy()[:-1] + 1, len(days) - 1)] = 0.03                   # a real effect: up 3% just after month end
    series["gold"] *= np.exp(np.cumsum(gain))
    monkeypatch.setattr(live, "ask_data", lambda: (series, ask.events_from(feeds.news_dates(), {})))
    monkeypatch.setattr(store, "save_user", lambda user, key, value: bool(saved.update({key: [dict(v) for v in value]})) or True)
    app = run("lab.py", username="dan")
    text = lambda: " ".join(m.value for m in app.markdown)

    def test_it(words):
        app.text_input[0].set_value(words)
        return button(app, "Test it").click().run()

    app = test_it("buy gold when it rains")
    assert not app.exception and "didn" in text() and "when it rains" in text() and "lab_log" not in saved
    app = test_it("Sell silver on Mondays, hold 1 day")
    assert not app.exception and "Sell silver at the close on a Monday" in text() and "Falls short on" in text() and "stay shut" in text()
    app = test_it("buy gold at month end, hold 2 days")
    assert not app.exception and "Clears the bar" in text() and len(saved["lab_log"]) == 2
    app = button(app, "Give it its one go at 2020 onwards").click().run()
    assert not app.exception and saved["lab_log"][1]["sealed"]["passed"] and "That was its one go" in text()
    assert not [b for b in app.button if "one go" in b.label]
    app = test_it("buy gold at the end of the month and hold for 2 days")                # the same idea, so not a new try
    assert len(saved["lab_log"]) == 2
    monkeypatch.setattr(ai, "ready", lambda: True)
    monkeypatch.setattr(ai, "ask", lambda *a, **k: {"side": "buy", "market": "gold", "hold": 3, "when": [{"kind": "weekday", "event": "Friday"}]})
    app = test_it("get me some shiny stuff before the weekend")
    app = button(app, "Let the AI have a go at reading it").click().run()
    assert not app.exception and "Buy gold at the close on a Friday" in text() and "The AI read this one" in text()
    st.cache_resource.clear()


def test_changing_a_test_and_running_it_forward(monkeypatch):
    import streamlit as st
    from algo_lab import adapt
    from terminal import ai, live, store
    st.cache_data.clear(), st.cache_resource.clear()
    monkeypatch.setattr(feeds.requests, "get", lambda *a, **k: (_ for _ in ()).throw(ConnectionError()))
    monkeypatch.setattr(feeds, "yahoo", lambda *a: pd.DataFrame())
    saved = {}
    monkeypatch.setattr(store, "save_user", lambda user, key, value: bool(saved.update({key: json.loads(json.dumps(value))})) or True)
    text = lambda: " ".join(m.value for m in app.markdown)

    def test_it(words):
        app.text_input[0].set_value(words)
        return button(app, "Test the change").click().run()

    app = run("auctions.py")
    assert "What if we changed it?" in text() and "Would it have been better?" not in text()
    app = test_it("buy after the auction and juggle")
    assert not app.exception and "I can&#x27;t test that yet." in text() and "juggle" in text() and "adapt_log" not in saved
    app = test_it("use 5-year bonds and buy after the auction")
    assert not app.exception and "US 5-year bonds" in text() and "Does it need that exact number?" in text() and "Sign in to run this from today" in text()
    assert saved == {}                                                                       # a guest has nowhere to save it
    app = test_it("only when the VIX is above 20")                                              # the prices are down
    assert not app.exception and "didn&#x27;t load" in text()

    app = run("auctions.py", username="dan")
    app = test_it("sell 3 days before")
    assert not app.exception and len(saved["adapt_log"]["Auctions"]) == 1 and saved["adapt_log"]["Auctions"][0]["seen"] == 7
    app = button(app, "Run it from today").click().run()
    assert not app.exception, app.exception[0].value
    kept = saved["running"][0]
    assert adapt.load(kept["key"])["enter"] == -3 and kept["since"] == str(pd.Timestamp.now(tz="Europe/London").date())
    assert "Your versions, from the day you made them" in text() and "already running" in text()

    monkeypatch.setattr(live, "followed", lambda *a: {"yours": {"closed": 2, "open": 1, "profit": 4.2, "line": pd.Series([1.0, 4.2], pd.to_datetime(["2027-01-12", "2027-02-10"]))},
                                                     "original": {"closed": 1, "open": 0, "profit": -1.0, "line": pd.Series(dtype=float)}})
    app = run("auctions.py", username="dan", running=saved["running"])
    assert not app.exception and "+4.20bp" in text() and "-1.00bp" in text()
    app = run("lab.py", username="dan", running=saved["running"])                               # and all of them are on the lab page
    assert not app.exception and "Auctions. Sell 3 trading days before" in text()

    monkeypatch.setattr(ai, "ready", lambda: True)
    monkeypatch.setattr(ai, "ask", lambda *a, **k: {"changes": {"enter": -7}})
    app = run("auctions.py")
    app = test_it("jump in a tad sooner")
    app = button(app, "Let the AI have a go at reading it").click().run()
    assert not app.exception and "Sell 7 trading days before" in text() and "The AI read this one" in text()
    st.cache_data.clear(), st.cache_resource.clear()


@pytest.mark.parametrize("page,words", [("trend.py", "only buy"), ("crowd.py", "sell after a week")])
def test_the_box_works_on_other_pages(page, words, world):
    app = run(page)
    app.text_input[0].set_value(words)
    app = button(app, "Test the change").click().run()
    assert not app.exception, app.exception[0].value
    assert "Is it the idea, or just luck?" in " ".join(m.value for m in app.markdown)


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


def test_you_vs_the_rule(monkeypatch):
    from algo_lab import simple
    from terminal import replay, store
    saved, answers = {}, iter([{"took": True, "out": None}, {"took": False, "out": None}])
    monkeypatch.setattr(store, "save_user", lambda user, key, value: bool(saved.update({key: list(value)})) or True)
    monkeypatch.setattr(replay, "play", lambda *a, **k: None)
    cases = feeds.simple_cases()
    app = run("simple.py", username="dan")
    text = lambda: " ".join(m.value for m in app.markdown)
    assert not app.exception and cases[0]["market"] not in text() and cases[0]["day"][:4] + "</" not in text()        # still hidden
    monkeypatch.setattr(replay, "play", lambda *a, **k: next(answers))
    app = app.run()
    assert not app.exception and cases[0]["market"] in text() and "Same as the rule." in text() and saved["rule_calls"] == [[0, True, None, simple.helped(0, 128), .5, 0, None, 0]]
    app = button(app, "Next one").click().run()
    assert not app.exception and "Skipped" in text() and saved["rule_calls"][1][:3] == [1, False, None]
    for view in ("Scores", "The test"):
        app = run("simple.py", rule_calls=saved["rule_calls"], rule_view=view)
        assert not app.exception and ("Your judgement" if view == "Scores" else "Failed.") in " ".join(m.value for m in app.markdown)


def test_changing_the_rule_settings(monkeypatch):
    from algo_lab import simple
    from terminal import live, replay, store
    played, saved = [], {}
    monkeypatch.setattr(store, "save_user", lambda user, key, value: bool(saved.update({key: list(value)})) or True)
    monkeypatch.setattr(replay, "play", lambda case, line, cost, key, helper, cut, target: played.append((line, cut, key, target)))
    app = run("simple.py", username="dan", rule_calls=[[0, True, None]])
    text = lambda: " ".join(m.value for m in app.markdown)
    assert not app.exception and played[-1][2] == "replay_0.5_0.0_0_1" and "1 of 128" in text() and "the bar." not in text()
    app.select_slider[1].set_value(0.5)
    app = button(app, "Use these").click().run()                                      # same signals, but not the one that was on screen
    assert not app.exception and played[-1][:3] == (0.5, 0.5, "replay_0.5_0.5_0_2") and "1 of 128" in text() and "4 settings" in text()
    app.select_slider[0].set_value(1.0)
    app = button(app, "Use these").click().run()
    assert not app.exception and played[-1][0] == 1.0 and f"0 of {len(live.rule_signals(1.0))} practice" in text()
    assert saved["rule_settings"] == [1.0, 0.5, 0] and saved["rule_tries"] == [[0.5, 0.5], [1.0, 0.5]] and "5 settings" in text()
    app = button(app, "Back to standard").click().run()
    assert not app.exception and app.session_state["rule_settings"] == [simple.LINE, simple.CUT, 0] and "1 of 128" in text()
    scores = run("simple.py", rule_calls=[[0, True, None], [0, True, None, True, 1.0, 0.0]], rule_settings=[1.0, 0.0], rule_view="Scores")
    assert not scores.exception and "took 1 of 1" in " ".join(m.value for m in scores.markdown)


def test_selling_half_and_taking_profit(monkeypatch):
    from terminal import replay
    played = []
    monkeypatch.setattr(replay, "play", lambda *a, **k: played.append(k["target"]))
    app = run("simple.py", rule_settings=[0.65, 0.4])                                  # saved before take profit existed
    text = lambda: " ".join(m.value for m in app.markdown)
    assert not app.exception and played[-1] == 0 and "or when steam runs out" not in text()
    app.select_slider[2].set_value(500)
    app = button(app, "Use these").click().run()
    assert not app.exception and played[-1] == 500 and "Out at £500, or when steam runs out" in text() and app.session_state["rule_tries"] == [[0.65, 0.4]]
    case = feeds.simple_cases()[0]
    monkeypatch.setattr(replay, "play", lambda *a, **k: {"took": True, "out": case["enter"] + 60, "half": case["enter"] + 20})
    app = run("simple.py")
    assert not app.exception and "The half you sold on the way" in text() and app.session_state["rule_calls"][0][6:] == [case["enter"] + 20, 0]
    app = run("simple.py", rule_calls=[*map(list, app.session_state["rule_calls"])], rule_view="Scores")
    assert not app.exception and "Does selling half early help?" in text()


def test_old_calls_still_count_and_the_steam_comparison_shows():
    old = [[0, True, None], [1, True, 300]]                                         # saved before the steam reading existed
    app = run("simple.py", rule_calls=old, rule_view="Scores")
    text = " ".join(m.value for m in app.markdown)
    assert not app.exception and "Your judgement" in text and "steam reading" not in text
    app = run("simple.py", rule_calls=old + [[2, True, 300, True], [3, True, 300, False]], rule_view="Scores")
    text = " ".join(m.value for m in app.markdown)
    assert not app.exception and "With the steam reading (1 so far)" in text and "at least 10 of each" in text


def trading(monkeypatch, names, at):
    """The trading account page with made-up prices, a clock we control, and a record of what was saved."""
    from terminal import live, paper_box, store
    from test_paper import world
    saved = {}
    monkeypatch.setattr(store, "save_user", lambda user, key, value: bool(saved.update({key: json.loads(json.dumps(value))})) or True)
    monkeypatch.setattr(paper_box, "clock", lambda: at[0])
    monkeypatch.setattr(live, "paper_markets", lambda markets, now: {name: world(now=now)[0]["Gold"] for name in markets if names is None or name in names})
    return saved


def said(app):
    return " ".join(m.value for m in app.markdown)


def tap(app, name):
    """Press a row in a list."""
    return next(b for b in app.button if b.key.startswith("go_") and b.label.replace("\\", "").startswith(f"**{name}**")).click().run()


def opened(app, market):
    app.query_params["market"] = market
    return app.run()


def names_in(app):
    return [b.label.replace("\\", "").split("**")[1] for b in app.button if b.key.startswith("go_")]


def test_the_trading_account_from_setup_to_the_end(monkeypatch):
    from algo_lab import paper
    at = [pd.Timestamp("2026-12-29T14:01Z")]
    saved = trading(monkeypatch, paper.MARKETS, at)
    labels = lambda app: [b.label for b in app.button if not b.key.startswith("go_")]
    app = run("trading.py", username="dan", rule_settings=[0.65, 0.4, 0])
    assert not app.exception and app.select_slider(key="paper_set_line").value == 0.65 and labels(app) == ["Lock in and start"]          # no trading yet
    app = app.select_slider(key="paper_set_line").set_value(0.8).run()
    app = app.select_slider(key="paper_set_risk").set_value(0.005).run()
    assert not app.exception and "£50.00" in said(app) and "of your pot" in said(app) and not saved
    app = tap(app, "Gold")                                                             # you can look before you lock it in, but not trade
    assert not app.exception and "Lock in your settings first" in said(app) and labels(app) == ["Back"]
    app = app.button(key="paper_back").click().run()
    assert app.select_slider(key="paper_set_line").value == 0.8
    app = button(app, "Lock in and start").click().run()
    assert not app.exception and saved["paper"]["line"] == 0.8 and saved["paper"]["risk"] == 0.005 and not app.select_slider and "36 altogether" in said(app)

    app.session_state["paper_view"] = "Equities"
    app.session_state["paper_equities"] = "Your list"
    app = app.run()
    assert not app.exception and "S&P 500" in names_in(app) and "UK gilts" not in names_in(app)
    app = tap(app, "S&P 500")
    assert not app.exception and app.query_params["market"] == "ES=F" and "S&amp;P 500</h2>" in said(app) and "joining late" in said(app)
    app = button(app, "Buy with the rule").click().run()
    assert not app.exception and "Your order to buy is in" in said(app) and saved["paper"]["orders"][0]["market"] == "S&P 500" and "Cancel" in labels(app)
    app = app.button(key="paper_back").click().run()
    assert app.session_state["paper_view"] == "Equities" and app.session_state["paper_equities"] == "Your list" and "S&P 500" in names_in(app)   # back where you were
    at[0] = pd.Timestamp("2026-12-30T15:01Z")                                          # come back the next day, on another device
    app = run("trading.py", username="dan", paper=saved["paper"])
    assert not app.exception and "Your open trades" in said(app)
    app = tap(app, "S&P 500")
    assert not app.exception and "with the rule. It closes by itself" in said(app) and saved["paper"]["fills"]
    app = button(app, "Sell half").click().run()
    assert not app.exception and "Sell half" not in labels(app) and "Get out" in labels(app)
    app = button(app, "Get out").click().run()
    assert not app.exception and "Your order to get out" in said(app)
    at[0] = pd.Timestamp("2026-12-31T15:01Z")
    app = opened(run("trading.py", username="dan", paper=saved["paper"]), "ES=F")
    app = button(app, "Get back in").click().run()
    assert not app.exception and len(saved["paper"]["orders"]) == 2 and "Your order to buy is in" in said(app)

    app = run("trading.py", username="dan", paper=saved["paper"])
    assert not app.exception and "Finished trades" in said(app)
    app = app.checkbox(key="paper_sure").check().run()
    app = app.button(key="paper_end").click().run()
    assert not app.exception and saved["paper"] is None and saved["paper_past"][0]["line"] == 0.8 and "Past simulations" in said(app)
    assert app.select_slider(key="paper_set_line").value == 0.8                       # the sliders are back, where you left them


def test_skipping_then_changing_your_mind(monkeypatch):
    from algo_lab import paper
    from test_paper import account
    saved = trading(monkeypatch, paper.MARKETS, [pd.Timestamp("2026-12-29T14:01Z")])
    app = run("trading.py", username="dan", paper=account(), paper_view="Bonds")
    assert "yields will fall" in said(app)
    app = button(tap(app, "US 10-year"), "Skip it").click().run()
    assert not app.exception and "You skipped this one" in said(app) and "Analysts" not in said(app)                 # bonds have no profits to forecast
    app = button(app, "Buy it after all").click().run()
    assert not app.exception and [o["took"] for o in saved["paper"]["orders"]] == [False, True]


def test_your_own_view(monkeypatch):
    from test_paper import account
    at = [pd.Timestamp("2026-12-29T14:01Z")]
    saved = trading(monkeypatch, None, at)
    app = opened(run("trading.py", username="dan", paper=account()), "MRNA")
    assert not app.exception and "Moderna</h2>" in said(app) and "biggest move in a day" in said(app) and "2:30pm" in said(app)
    app = button(app, "Trade my view").click().run()
    assert app.warning and not saved["paper"]["orders"]                                 # it wants a reason first
    app.radio[0].set_value("Sell")
    app.text_input(key="own_why_Moderna").set_value("Everyone already <b>knows</b> about it")
    app = button(app, "Trade my view").click().run()
    made = saved["paper"]["orders"][0]
    assert not app.exception and made["own"] and made["side"] == -1 and "&lt;b&gt;knows" in said(app)
    at[0] = pd.Timestamp("2026-12-30T15:01Z")
    app = tap(run("trading.py", username="dan", paper=saved["paper"]), "Moderna")
    app = app.button(key="own_half").click().run()
    app = app.button(key="own_out").click().run()
    assert not app.exception and saved["paper"]["orders"][0]["half"] and saved["paper"]["orders"][0]["out"] and "Your order to get out" in said(app)
    assert "Your trades in this" in said(app) and said(app).count("&lt;b&gt;knows") == 2               # your reason is kept with the trade
    app = run("trading.py", username="dan", paper=saved["paper"])
    assert not app.exception and any("Getting out, own" in b.label.replace("\\", "") for b in app.button)


def listed(monkeypatch):
    """A short list of companies, and the account's page with a price for anything."""
    from algo_lab import simple
    from terminal import live
    row = lambda name, year, since, side: {"name": name, "index": "S&P 500", "year": year, "week": 1.0, "strength": 1.0, "pace": 1.0, "usual": 2.0, "day": "2026-12-28",
                                           "calls": [[len(simple.LINES), side, since]]}
    says = {"PFE": 10.0, "DELL": 0.0, "RH": -10.0}
    monkeypatch.setattr(live, "forecast", lambda ticker: None)
    shares = {"PFE": row("Pfizer", 40, "2026-12-01", 1), "DELL": row("Dell <Tech> $1$", 190, "2025-08-07", 1), "RH": row("RH", -69, "<2025-04-01", -1), "MRNA": row("Moderna, Inc.", 670, "2026-01-21", 1)}
    for t, x in says.items():
        shares[t]["forecast"] = {"change": x, "people": 9, "loss": False, "day": "2026-12-28"}
    monkeypatch.setattr(live, "movers", lambda: {"date": "2026-12-28", "checked": 4, "shares": shares})
    return trading(monkeypatch, None, [pd.Timestamp("2026-12-29T14:01Z")])


def test_big_movers(monkeypatch):
    from test_paper import account
    saved = listed(monkeypatch)
    app = run("trading.py", username="dan", paper=account(), paper_view="Equities")
    assert not app.exception and "4 companies" in said(app) and names_in(app) == ["Moderna, Inc.", "Dell <Tech> $1$", "Pfizer"]
    assert all(any(x in b.label for b in app.button) for x in ("green[Backed]", "gray[Not backed]", "gray[No data]"))
    app = app.toggle(key="paper_backed").set_value(True).run()
    assert names_in(app) == ["Pfizer"]
    app = app.toggle(key="paper_backed").set_value(False).run()
    app.session_state["paper_order"] = "Newest signals"
    app = app.run()
    assert names_in(app) == ["Pfizer", "Moderna, Inc.", "Dell <Tech> $1$"]
    app = tap(app, "Pfizer")
    labels = [b.label for b in app.button]
    assert not app.exception and "at the same price" in said(app) and "Buy with the rule" in labels and "Skip it" not in labels and not saved["paper"]["extra"]
    assert "PFE, in the S&amp;P 500" in said(app) and "up 10% in 90 days" in said(app) and "Backed</b>" in said(app)
    app = button(app, "Buy with the rule").click().run()
    made = saved["paper"]
    assert not app.exception and made["extra"]["Pfizer"]["ticker"] == "PFE" and made["extra"]["Pfizer"]["rule"] and made["extra"]["Pfizer"]["added"] == made["orders"][0]["made"]
    app = app.button(key="paper_back").click().run()
    assert names_in(app) == ["Pfizer", "Moderna, Inc.", "Dell <Tech> $1$"]                                    # still on newest signals
    app.session_state["paper_way"] = "Sell"
    app = app.run()
    assert not app.exception and names_in(app) == ["RH"] and any("Pre Apr 25" in b.label for b in app.button)
    app = opened(run("trading.py", username="dan", paper=account()), "MRNA")                                    # already in the account under its own name
    assert not app.exception and "Skip it" in [b.label for b in app.button]


def test_the_score_page(monkeypatch):
    from algo_lab import analysts
    from terminal import live
    from test_paper import account
    listed(monkeypatch)
    app = run("trading.py", username="dan", paper=account(), paper_view="Equities", paper_equities="Score")
    assert not app.exception and "too early to tell" in said(app)
    monkeypatch.setattr(live, "signal_log", lambda: [{"label": g, "m1": 1.5, "m3": 2.5} for g in (analysts.BACKED, analysts.NOT)] * 100)
    app = run("trading.py", username="dan", paper=account(), paper_view="Equities", paper_equities="Score")
    assert not app.exception and "enough here now" in said(app) and "+2.5%" in said(app)


def test_what_a_markets_page_says(monkeypatch):
    from algo_lab import analysts, paper, simple
    from terminal import paper_box
    from test_paper import account
    trading(monkeypatch, None, [pd.Timestamp("2026-12-29T14:01Z")])
    app = opened(run("trading.py", username="dan", paper=account()), "GC=F")
    assert not app.exception and "the rule lost money in its final test" in said(app) and "Result</th>" not in said(app)       # commodity results since 2015 stay hidden
    app = opened(run("trading.py", username="dan", paper=account()), "ZN=F")
    assert not app.exception and "Past signals" in said(app) and "Result</th>" in said(app) and "Is it still moving?" in said(app)
    for span in ("3 months", "5 years", "All"):
        app.session_state["paper_span"] = span
        app = app.run()
        assert not app.exception
    r = {"side": -1.0, "steam": simple.OUT}
    assert paper_box.summary(r, analysts.NOT) == ("The rule says sell, but the move has run out of steam and analysts don't back it.", False)
    assert paper_box.summary(r | {"steam": simple.BUILDING}, analysts.BACKED) == ("The rule says sell, and the move is still going strong, and analysts back it.", True)
    assert "fallen over the last year, so the move behind this signal has gone" in paper_box.summary({"side": 1.0, "steam": simple.BUILDING, "health": simple.GONE}, None)[0]
    assert "both are now against" in paper_box.summary({"side": -1.0, "steam": simple.BUILDING, "health": simple.FLIPPED}, None)[0]
    assert [paper_box.ago(d) for d in (0, 1, 15, 60, 355, 600)] == ["at the last close", "1 day ago", "3 weeks ago", "3 months ago", "17 months ago", "2 years ago"]
    assert paper.MARKETS["Gold"] == "GC=F"


def test_an_address_someone_typed(monkeypatch):
    from terminal import live
    from test_paper import account
    trading(monkeypatch, ["Gold"], [pd.Timestamp("2026-12-29T14:01Z")])
    monkeypatch.setattr(live, "share", lambda t: ("", "Couldn't find that one.") if t == "ZZZZ" else ("New Co", ""))
    for typed, answer in (("<script>", "a market. Go back"), ("ZZZZ", "find that one"), ("NEW", "only just started trading")):
        app = opened(run("trading.py", username="dan", paper=account()), typed)
        assert not app.exception and answer in said(app) and "<script>" not in said(app)
        assert not app.button(key="paper_back").click().run().exception


def test_searching_for_a_company(monkeypatch):
    from terminal import live
    from test_paper import account
    saved = listed(monkeypatch)
    monkeypatch.setattr(live, "find", lambda text: [("PLTR", "Palantir", "NASDAQ"), ("PFE", "Pfizer", "NYSE")] if "pal" in text.lower() else [])
    monkeypatch.setattr(live, "share", lambda ticker: ("Palantir", ""))
    fresh = lambda **k: run("trading.py", username="dan", paper=account(**k))
    app = fresh()
    assert not app.exception and {"RH (RH)", "Gold", "Pfizer (PFE)"} <= set(app.selectbox[0].options)
    app = app.selectbox[0].set_value("RH (RH)").run()
    assert not app.exception and app.query_params["market"] == "RH"
    app.text_input(key="own_why_RH").set_value("It has fallen too far")
    app = button(app, "Trade my view").click().run()
    assert not app.exception and saved["paper"]["extra"]["RH"]["rule"] is False and saved["paper"]["orders"][0]["own"] and "It has fallen too far" in said(app)
    mine = run("trading.py", username="dan", paper=saved["paper"], paper_view="Equities", paper_equities="Your list")
    assert not mine.exception and sum("Own idea" in b.label for b in mine.button) == 1

    def typed(text):
        app = fresh()
        app.session_state["paper_asked"] = text                                     # what the box does with something that isn't on its list
        return app.run()
    app = typed("palantir")
    assert not app.exception and names_in(app)[0] == "Palantir" and "Pfizer" not in names_in(app)[:2]               # Pfizer is on the list already
    app = tap(app, "Palantir")
    assert not app.exception and "Palantir</h2>" in said(app) and not saved["paper"]["extra"]                       # looking doesn't add it
    app = button(app, "Buy with the rule").click().run()
    assert not app.exception and saved["paper"]["extra"]["Palantir"]["ticker"] == "PLTR"
    app = typed("<b>nothing")
    assert not app.exception and "Nothing found for &lt;b&gt;nothing" in said(app)
    app = opened(fresh(extra={f"Share {k}": {"ticker": f"S{k}", "added": "2026-12-28T10:00:00+00:00", "rule": False} for k in range(30)}), "PFE")
    assert not app.exception and "You can look, but not trade" in said(app) and not {"Buy with the rule", "Trade my view"} & {b.label for b in app.button}


def test_a_company_too_new_for_the_rule(monkeypatch):
    from algo_lab import paper
    from terminal import live
    from test_paper import account, world
    saved = trading(monkeypatch, None, [pd.Timestamp("2026-12-29T14:01Z")])
    monkeypatch.setattr(live, "share", lambda ticker: ("New Co", ""))
    monkeypatch.setattr(live, "forecast", lambda ticker: None)

    def prices(closes):
        def get(markets, now):
            gold = world(now=now)[0]["Gold"]
            return {n: gold if n in paper.MARKETS else paper.Market(gold.daily.iloc[-closes:], gold.bars) for n in markets}
        monkeypatch.setattr(live, "paper_markets", get)
    for closes in (3, 25, 60):
        prices(closes)
        app = opened(run("trading.py", username="dan", paper=account()), "NEWCO")
        assert not app.exception and "TOO NEW" in said(app) and "Since start" in said(app) and "not trade it yet" in said(app) and "The checks" not in said(app)
        assert not {"Buy with the rule", "Trade my view"} & {b.label for b in app.button}
    for closes in (61, 300):                                                        # enough to size a trade, not enough for the rule
        prices(closes)
        app = opened(run("trading.py", username="dan", paper=account()), "NEWCO")
        assert not app.exception and "TOO NEW" in said(app) and "Buy with the rule" not in {b.label for b in app.button}
        app.session_state["own_size_New Co"] = "Half"
        app.text_input(key="own_why_New Co").set_value("I think it goes up")
        app = button(app, "Trade my view").click().run()
        assert not app.exception and saved["paper"]["orders"][0]["size"] == .5 and saved["paper"]["extra"]["New Co"]["rule"] is False
    mine = run("trading.py", username="dan", paper=saved["paper"], paper_view="Equities", paper_equities="Your list")
    assert not mine.exception and sum("Too new" in b.label for b in mine.button) == 1


def test_a_trade_whose_momentum_has_gone(monkeypatch):
    from terminal import live
    from test_paper import account, order, turned
    trading(monkeypatch, None, [pd.Timestamp("2027-01-08T15:02Z")])
    monkeypatch.setattr(live, "paper_markets", lambda markets, now: {n: turned("2026-12-30")[0]["Gold"] for n in markets})
    app = run("trading.py", username="dan", paper=account(orders=[order()], line=1.4))
    assert not app.exception and "Worth another look" in said(app) and "36 trades left or skipped" in said(app)
    assert any(b.key.startswith("go_look_") and "30 Dec 26" in b.label for b in app.button)
    app = opened(app, "GC=F")
    assert not app.exception and "BUY, momentum" in said(app) and "still going strong" not in said(app) and "Would you still buy it today?" in said(app)
    app = run("trading.py", username="dan", paper=account(line=1.4))
    assert not app.exception and "Worth another look" not in said(app)


def test_choosing_how_big(monkeypatch):
    from test_paper import account
    saved = trading(monkeypatch, None, [pd.Timestamp("2026-12-29T14:01Z")])
    app = opened(run("trading.py", username="dan", paper=account()), "GC=F")
    assert "make or lose you £25.00" in said(app)
    app.session_state["paper_size_GC=F"] = "Triple"
    app = app.run()
    assert not app.exception and "make or lose you £75.00" in said(app)
    app = button(app, "Buy with the rule").click().run()
    assert not app.exception and saved["paper"]["orders"][0]["size"] == 3
    app = run("trading.py", username="dan", paper=saved["paper"])
    assert not app.exception and "Your sizing" in said(app)


def test_a_name_when_yahoo_refuses_the_details(monkeypatch):
    import yfinance
    from terminal import feeds
    monkeypatch.setattr(yfinance, "Ticker", lambda t: type("T", (), {"info": {}})())
    monkeypatch.setattr(feeds, "find", lambda text: [("ANTD", "Another", ""), ("ANT", "Anthropic, PBC", "NASDAQ")])
    assert feeds.share("ANT") == ("Anthropic, PBC", "") and feeds.share("ZZZ")[0] == ""


def test_what_the_search_box_does_with_what_you_type(monkeypatch):
    from terminal import paper_box
    names, went = {"Gold": "GC=F", "Dell Technologies (DELL)": "DELL", "Barclays (BARC.L)": "BARC.L", "Barratt (BTRW.L)": "BTRW.L"}, []
    monkeypatch.setattr(paper_box, "S", {})
    monkeypatch.setattr(paper_box, "go", lambda ticker, spot="": went.append(ticker))
    for text in ("Gold", "dell", "barc.l", "barcl", "bar", "Palantir", "  "):
        paper_box.S["paper_search"] = text
        paper_box.searched(names)
        went.append(paper_box.S["paper_asked"])
    assert went == ["GC=F", None, "DELL", None, "BARC.L", None, "BARC.L", None, "bar", "Palantir", None]


def test_the_script_that_moves_you_around():
    from terminal.paper_box import moved
    assert "scrollTo(0, 0)" in moved("DELL", "") and "popstate" in moved("DELL", "") and "DELL" not in moved("DELL", "")       # the address never gets into the script
    assert ".st-key-go_movers_DELL" in moved("", "go_movers_DELL") and "popstate" not in moved("", "go_movers_DELL")
    assert moved("", "x');alert(1)//") == "" and moved("", "") == ""


def test_shares_you_added_last_time(monkeypatch):
    listed(monkeypatch)
    before = {"pot": 10_000, "fee": 2.0, "risk": .0025, "line": .5, "cut": 0.0, "target": 0, "extra": {"Pfizer": {"ticker": "PFE", "added": "2026-12-28T10:00:00+00:00", "rule": False}}}
    app = run("trading.py", username="dan", paper_draft=before, paper_preview="Equities")
    assert not app.exception and app.multiselect[0].value == ["Pfizer"] and "Pfizer" in names_in(app)
    app.multiselect[0].set_value([])
    app = app.run()
    assert not app.exception and not app.multiselect and "Pfizer" not in names_in(app)


def test_an_account_from_before_the_lock(monkeypatch):
    from test_paper import account, order
    trading(monkeypatch, ["Gold"], [pd.Timestamp("2026-12-29T14:01Z")])
    old = {k: v for k, v in account().items() if k not in ("locked", "risk")} | {"line": 0.65}
    app = run("trading.py", username="dan", paper=old)
    assert not app.exception and app.select_slider(key="paper_set_line").value == 0.65               # no trades yet, so still open to change
    app = run("trading.py", username="dan", paper=old | {"orders": [order()]})
    assert not app.exception and not app.select_slider and "Locked until you end" in said(app) and "didn't load" in app.warning[0].value
    app = run("trading.py", username="dan", paper=old | {"orders": [order()]}, paper_view="Bonds")
    assert not app.exception and "Prices for these" in said(app)
    guest = run("trading.py")
    assert not guest.exception and guest.warning


def test_entry_point_loads(world):
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60).run()
    assert not app.exception, app.exception[0].value
    assert "username" not in app.session_state and "as a guest" in said(app) and "Overview</h1>" not in said(app)      # the welcome screen, and no page behind it
    app = button(app, "Continue as guest").click().run()
    assert not app.exception and app.session_state["guest"] and not app.text_input and "Continue as guest" not in [b.label for b in app.button]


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


def test_the_new_weights_page():
    app = run("weights.py")
    text = " ".join(m.value for m in app.markdown)
    assert not app.exception and "Failed." in text and "63%" in text and "99%" in text and "£86,342" in text and "£191,773" in text


def test_the_readings_on_a_markets_page(monkeypatch):
    from algo_lab import paper, stage
    from test_paper import account
    trading(monkeypatch, None, [pd.Timestamp("2026-12-29T14:01Z")])
    app = opened(run("trading.py", username="dan", paper=account()), "GC=F")
    assert not app.exception and "Where are we in the move?" in said(app) and "Steady or jumpy?" in said(app) and "Is it wilder than usual?" in said(app)
    assert "Is the rule working lately?" not in said(app) and "priced in?" not in said(app) and not app.warning              # those two are only for companies
    real = paper.reading
    for word, text in ((stage.CAREFUL, "Careful. Volatility is 2.1 times normal"), (stage.STAY_OUT, "Don't trade this one right now")):
        monkeypatch.setattr(paper, "reading", lambda *a, word=word: real(*a) | {"wild": 2.1, "warning": word})
        app = opened(run("trading.py", username="dan", paper=account()), "GC=F")
        assert not app.exception and text in app.warning[0].value and "Buy with the rule" in [b.label for b in app.button]    # it warns, and you can still trade
        assert any(", wild" in b.label for b in run("trading.py", username="dan", paper=account()).button)


def test_a_companys_news_and_the_scores(monkeypatch):
    from algo_lab import speed
    from terminal import live
    from test_paper import account
    listed(monkeypatch)
    shares = live.movers()["shares"]
    shares["PFE"] |= {"shape": [1, "Jumpy", .7, 2], "news": ["2026-12-15", 1], "month": 6.0, "wild": 1.0}
    group = {"companies": 9, "news": 400, "first": 7.0, "curve": [0.0] * 6, "older": [0, 1], "newer": [0, 1], "slow": False, "k": None, "days": 0}
    found = {"date": "2026-12-28", "from": "2017-03-29", "groups": {"US, less covered": group}, "companies": {}}
    monkeypatch.setattr(live, "speeds", lambda: found)
    app = opened(run("trading.py", username="dan", paper=account()), "PFE")
    assert not app.exception and "Is its last big news priced in?" in said(app) and "in the price on the day" in said(app) and "Is the rule working lately?" in said(app) and "Too early" in said(app)
    score = lambda: run("trading.py", username="dan", paper=account(), paper_view="Equities", paper_equities="Score")
    app = score()
    assert not app.exception and "probably missed it" in said(app) and "Is the rule still working?" in said(app) and "steady ones" in said(app) and "fewer people" in said(app)
    group |= {"slow": True, "days": 20}
    assert "slow to sink in for US companies with few analysts" in said(score()) and speed.AFTER[3] == 20
    monkeypatch.setattr(live, "speeds", lambda: {"date": None, "groups": {}, "companies": {}})
    weeks = pd.date_range("2027-01-04", periods=30, freq="7D")
    monkeypatch.setattr(live, "signal_log", lambda: [{"label": "Backed", "seen": str(d.date()), "month": 6.0, "d5": -4.0, "m1": -6.0} for d in weeks for _ in range(9)])
    app = score()
    assert not app.exception and "Struggling." in said(app) and "News days" not in said(app)


def test_the_sharpe_section(monkeypatch):
    from algo_lab import paper
    from test_paper import account
    trading(monkeypatch, None, [pd.Timestamp("2026-12-29T14:01Z")])
    app = run("trading.py", username="dan", paper=account())
    assert not app.exception and "For the risk you took" in said(app) and "more trading days before" in said(app)
    real = paper.results
    one = lambda x, low, high: {"days": 60, "sharpe": x, "low": low, "high": high, "years": (1.96 / x) ** 2 if x > 0 else None}
    monkeypatch.setattr(paper, "results", lambda *a: real(*a) | {"sharpe": {"you": one(1.5, -2.5, 5.5), "rule": one(-.4, -4.4, 3.6)}})
    app = run("trading.py", username="dan", paper=account())
    assert not app.exception and "1.50" in said(app) and "-2.5 to 5.5" in said(app) and "just be luck" in said(app) and "yours 20 months" in said(app)
    none = {"days": 60, "sharpe": None, "low": None, "high": None, "years": None}
    monkeypatch.setattr(paper, "results", lambda *a: real(*a) | {"sharpe": {"you": none, "rule": one(1.0, .5, 1.5)}})
    app = run("trading.py", username="dan", paper=account())
    assert not app.exception and "no trades yet" in said(app) and "just be luck" not in said(app)


def test_the_steady_risk_page():
    app = run("steady.py")
    text = " ".join(m.value for m in app.markdown)
    assert not app.exception and "Failed." in text and "Both (best)" in text and "90%" in text and "£263,618" in text and "+0.05" in text and "-0.18 to +0.28" in text


def test_the_safety_limit_page():
    app = run("limit.py")
    text = " ".join(m.value for m in app.markdown)
    assert not app.exception and "Passed." in text and "£232,643" in text and "99%" in text and "27% smaller" in text and "110%" in text and "£413" in text and "£166" in text and "one big event" in text
    assert "Failed." in text and "-£25k" in text and "£8.2k" in text and "50% of random versions" in text


def test_the_getting_in_earlier_page():
    app = run("early.py")
    text = " ".join(m.value for m in app.markdown)
    assert not app.exception and "Failed." in text and "0.13" in text and "93.7%" in text and "2.3%" in text and "-£351k" in text and "-£419k" not in text and "£419k" in text
