"""What went wrong with futures on 30 December 2026, so it can't come back quietly."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from algo_lab import paper
from terminal import feeds, ideas, live, paper_box, ui

DAY = pd.Timestamp("2026-12-30")
GAS = {"price": 2.733, "before": 2.766, "days": [DAY], "name": "Natural Gas Feb 27", "exchange": "NYM"}


def gas(last=(3.444, 2.987, 3.080, 2.733)):
    """Natural gas as Yahoo sent it: January until the 29th, then February."""
    old = 3.4 * np.cumprod(1 + np.random.default_rng(0).normal(0, .02, 80))
    return pd.DataFrame({"Natural gas": [*old, *last]}, pd.bdate_range(end=DAY, periods=80 + len(last)))


@pytest.fixture(autouse=True)
def nothing_kept():
    import streamlit as st
    st.cache_data.clear(), st.cache_resource.clear()
    yield
    st.cache_data.clear(), st.cache_resource.clear()


def yahoo_says(monkeypatch, frame, meta=None):
    import yfinance as yf
    asked = []

    class Ticker:
        def __init__(self, name):
            self.history_metadata, self.info = meta or {}, {"underlyingSymbol": "BZH27.NYM"}

        def history(self, **k):
            asked.append(k)
            return frame[frame.index >= pd.Timestamp(k["start"]).tz_localize(frame.index.tz)] if "start" in k else frame

    monkeypatch.setattr(yf, "Ticker", Ticker)
    return asked


def test_a_day_of_zeros_cant_close_a_trade_idea(monkeypatch):
    days = pd.bdate_range("2026-12-01", DAY, tz="America/New_York")
    frame = pd.DataFrame({"High": 3650.0, "Low": 3550.0, "Close": 3600.0}, days)
    frame.iloc[-1, :2] = 0.0
    asked = yahoo_says(monkeypatch, frame)
    bars = feeds.yahoo_bars("GC=F", "2026-12-24")
    assert bars.index[0] == pd.Timestamp("2026-12-24") and bars.index[-1] == pd.Timestamp("2026-12-29") and (bars > 0).all().all()
    assert pd.Timestamp(asked[0]["start"]) <= pd.Timestamp("2026-12-10")                       # a short request gets nothing for futures
    for way, target, stop in (("BUY", 4700, 2500), ("SELL", 2500, 4700)):
        idea = {"status": "Open", "direction": way, "entry_price": 3600, "target": target, "stop": stop, "date": "2026-12-02"}
        assert ideas.score(idea, feeds.yahoo_bars("GC=F", "2026-12-02"))["status"] == "Open"


def test_the_days_move_stays_in_one_contract():
    plain = feeds.snapshot(gas(), DAY).loc["Natural gas"]
    assert plain["change"] == pytest.approx(-11.27, abs=.01)                                    # what the front page said
    row = feeds.snapshot(gas(), DAY, {"Natural gas": GAS}).loc["Natural gas"]
    assert row["change"] == pytest.approx(-1.19, abs=.01) and abs(row["z"]) < 1.5 and row["switched"] and not row["unsure"] and row["before"] == 2.766
    same = feeds.snapshot(gas((3.4, 2.766, 2.733)), DAY, {"Natural gas": GAS}).loc["Natural gas"]
    assert not same["switched"] and same["change"] == pytest.approx(-1.19, abs=.01)


@pytest.mark.parametrize("found", [None, GAS | {"days": [pd.Timestamp("2026-12-28")]}, GAS | {"price": 3.1}], ids=["nothing", "another day", "another price"])
def test_a_move_that_cant_be_checked_is_marked(found):
    row = feeds.snapshot(gas(), DAY, {"Natural gas": found}).loc["Natural gas"]
    assert row["unsure"] and not row["switched"]


def test_the_table_says_which_contract_changed(monkeypatch):
    sent, said = [], []
    monkeypatch.setattr(ui, "_rows", lambda **k: (sent.append(k["data"]["html"]), SimpleNamespace(open=None))[1])
    monkeypatch.setattr(ui, "source", said.append)
    for found, mark in ((GAS, "†"), (None, "‡")):
        ui.market_table(gas(), feeds.snapshot(gas(), DAY, {"Natural gas": found}), ["Natural gas", "Gold"], {"Natural gas": "Yahoo Finance"})
        assert f"Natural gas{mark}" in sent[-1] and mark in " ".join(said) and said[-1] == "Not loading right now: Gold."
        said.clear()


def test_finding_the_exact_contract(monkeypatch):
    name = lambda n, exchange="NYM", t="NG=F": feeds.contract_ticker(t, {"name": n, "exchange": exchange}, DAY)
    assert name("Natural Gas Feb 27") == "NGG27.NYM" and name("Live Cattle Futures,Feb-2027", "CME", "LE=F") == "LEG27.CME"
    assert name("Chicago SRW Wheat Futures,Mar-2", "CBT", "ZW=F") == "ZWH27.CBT" and name("Gold Dec 26", "CMX", "GC=F") == "GCZ26.CMX"
    yahoo_says(monkeypatch, pd.DataFrame())
    assert name("Brent Crude Oil Last Day Financ", t="BZ=F") == "BZH27.NYM"
    closes = pd.DataFrame({"NGG27.NYM": [2.771, 2.766, 2.733]}, pd.bdate_range(end=DAY, periods=3))
    monkeypatch.setattr(feeds, "yahoo", lambda *a: closes)
    assert feeds.contract_closes("NG=F", GAS)[0] == "NGG27.NYM"
    assert feeds.contract_closes("NG=F", GAS | {"price": 3.0}) is None                          # a wrong guess can't get through


def bars(start, periods, freq, price=100.0):
    return pd.DataFrame({"Open": price, "Close": price}, pd.date_range(start, periods=periods, freq=freq, tz="UTC"))


def test_the_account_asks_for_enough_days_and_keeps_each_markets_last_prices(monkeypatch):
    asked, failing = [], set()

    def intraday(tickers, period, every):
        asked.append((period, every))
        return {t: bars("2026-12-30 12:00", 12, "5min") for t in tickers if t not in failing}

    monkeypatch.setattr(feeds, "intraday", intraday)
    assert set(live._paper_now(["GC=F", "AAPL"])) == {"GC=F", "AAPL"} and asked == [("10d", "5m")]
    live._paper_now.clear(), failing.add("GC=F")
    assert set(live._paper_now(["GC=F", "AAPL"])) == {"GC=F", "AAPL"} and not live._all_arrived("minutes", ["GC=F", "AAPL"])     # only part arrived
    live._paper_now.clear(), failing.add("AAPL")
    assert set(live._paper_now(["GC=F", "AAPL"])) == {"GC=F", "AAPL"}                           # and then nothing did


def test_old_five_minute_prices_dont_hide_newer_hourly_ones():
    short, long = bars("2026-12-30 14:00", 12, "5min", 5.0), bars("2026-12-30 10:00", 10, "h", 1.0)
    line = live._one_line(long, short)
    assert line.index.is_monotonic_increasing and line.index.is_unique and line.index[-1] == long.index[-1]
    assert (line.loc["2026-12-30 14:00":"2026-12-30 14:55", "Close"] == 5).all() and live._one_line(long, short.iloc[:0]) is long


def test_a_short_answer_is_asked_for_again_soon(monkeypatch):
    clock, calls = [1000.0], []
    monkeypatch.setattr(live, "time", SimpleNamespace(time=lambda: clock[0]))
    monkeypatch.setattr(feeds, "futures_day", lambda t: calls.append(1) or ({} if len(calls) < 3 else {x: GAS for x in t}))
    assert live.futures_day(["NG=F"]) == {} and live.futures_day(["NG=F"]) == {} and len(calls) == 1
    clock[0] += 121
    live.futures_day(["NG=F"])
    clock[0] += 60
    live.futures_day(["NG=F"])
    assert len(calls) == 2                                                                      # not every time
    clock[0] += 121
    assert live.futures_day(["NG=F"]) and live.futures_day(["NG=F"]) and len(calls) == 3        # and then it's kept as usual


def test_the_front_page_keeps_a_market_that_didnt_arrive(monkeypatch):
    both = pd.DataFrame({"S&P 500": 1.0, "Gold": 2.0}, pd.bdate_range(end=DAY, periods=5))
    monkeypatch.setattr(feeds, "price_history", lambda *a: (both, {"S&P 500": "Yahoo Finance", "Gold": "Yahoo Finance"}))
    live._prices()
    live._prices.clear()
    monkeypatch.setattr(feeds, "price_history", lambda *a: (both[["S&P 500"]], {"S&P 500": "Yahoo Finance"}))
    frame, source = live._prices()
    assert list(frame) == ["S&P 500", "Gold"] and source["Gold"] == live.EARLIER and frame["Gold"].iloc[-1] == 2


def test_a_change_of_contract_cant_set_off_a_take_profit():
    """Bought at 2.80 in February. The daily close is still January, at 3.08, so only the daily close shows a profit."""
    days = pd.bdate_range(end="2026-12-29", periods=700)
    daily = pd.Series(2.8 * np.exp(np.random.default_rng(1).normal(0, .02, 700)), days)
    daily.iloc[-3:] = 3.08
    market = paper.Market(daily, bars("2026-12-23 00:00", 24 * 7, "h", 2.80))
    account = {"fee": 1.0, "pot": 10_000, "line": .65, "cut": .4}
    made = pd.Timestamp("2026-12-24T10:00Z")
    run = lambda name, kept: paper.trade(name, market, paper.Fills(kept), account, 1, made, None, target=1.0)
    assert run("Natural gas", {})["status"] == "Open"
    assert run("Apple", {})["left"] is not None                                                 # shares only have one price, so nothing changes for them
    hit = next(t for t in (daily.index.tz_localize("UTC") + paper.SETTLED) if t > made and daily[t.tz_localize(None).normalize()] == 3.08)
    already = {f"Natural gas|{hit.isoformat()}": [hit.isoformat(), 2.8]}
    assert run("Natural gas", already)["left"] == hit                                           # one that already went through stays


def test_price_times_say_how_old_each_kind_is():
    now, daily = pd.Timestamp("2026-12-30T19:45Z"), pd.Series([1.0], [pd.Timestamp("2026-12-29")])
    markets = {"Gold": paper.Market(daily, bars("2026-12-30 19:00", 1, "5min")), "Apple": paper.Market(daily, bars("2026-12-30 19:40", 1, "5min"))}
    said = paper_box.price_times(markets, now)
    assert "US futures 19:00" in said and "shares and funds 19:40" in said and "shut" not in said
    assert "shut" in paper_box.price_times(markets, now + pd.Timedelta(days=3)) and "Wednesday 30 December at 19:00" in paper_box.price_times(markets, now + pd.Timedelta(days=3))
