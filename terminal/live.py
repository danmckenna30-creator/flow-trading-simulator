"""Cached versions of the feeds, shared by every page and visitor."""
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple

import pandas as pd
import streamlit as st

from . import feeds, flow, flow_lab
from .config import SECTORS


@st.cache_data(ttl=600, show_spinner=False)
def _prices():
    return feeds.price_history()


@st.cache_data(ttl=3600, show_spinner=False)
def _rates():
    with ThreadPoolExecutor(3) as pool:
        us, sonia, latest = pool.submit(feeds.us_curve), pool.submit(feeds.sonia), pool.submit(feeds.boe_latest)
        z = latest.result()
        return {"us_curve": us.result(), "sonia": sonia.result(), "gilt_curve": feeds.gilt_curve(z),
                "swap_curve": feeds.swap_curve(z), "sonia_forwards": feeds.sonia_forwards(z), "at": time.time()}


def _fresh_rates():
    """Good data is kept for an hour. After a failed download, try again in two minutes."""
    r = _rates()
    failed = r["sonia_forwards"].empty or feeds.business_days_old(r["gilt_curve"]) > 10
    if failed and time.time() - r["at"] > 120:
        _rates.clear()
        r = _rates()
    return r


def prices():
    with st.spinner("Loading prices"):
        return _prices()


def rates():
    """Gilt and Treasury history, SONIA forwards and SONIA itself."""
    with st.spinner("Loading yields"):
        r = _fresh_rates()
    return r["gilt_curve"], r["us_curve"], r["sonia_forwards"], r["sonia"]


@st.cache_data(ttl=3600, show_spinner=False)
def auction_inputs():
    """The US overnight rate and the coming 10-year auctions, for the live tracker."""
    return feeds.fed_funds(latest=True), feeds.auction_calendar()["date"]


@st.cache_data(ttl=6 * 3600, show_spinner="Loading commodity prices and fund positions")
def commodity_history(markets: dict):
    """Every price and weekly fund position for each market. A market with either one missing is left out."""
    with ThreadPoolExecutor(8) as pool:
        frame = pool.submit(feeds.yahoo, [t for _, t in markets.values()], "max")
        funds = {m: pool.submit(feeds.speculators, code) for m, (code, _) in markets.items()}
    prices = frame.result() if frame.exception() is None else {}
    return {m: (prices[t].dropna(), funds[m].result()) for m, (_, t) in markets.items() if t in prices and funds[m].exception() is None}


@st.cache_resource(ttl=6 * 3600, show_spinner="Loading the lab")
def lab_data() -> dict:
    """Everything the lab's backtests need. The commodity ideas are left out if their prices don't load."""
    from algo_lab import lab, momentum
    data = {"gilts": feeds.gilt_history(), "sonia": feeds.sonia_history(), "treasuries": feeds.treasury_history(), "fed_funds": feeds.fed_funds(),
            "auctions": {b: feeds.us_auctions(b) for b in lab.BOND_YEARS}, "mix": lab.mix_of_funds(feeds.fund_positions()),
            "rides": feeds.crowd_rides(), "gilt_auctions": feeds.gilt_auctions(), "news": feeds.news_dates()}
    history = commodity_history(momentum.MARKETS)
    if len(history) == len(momentum.MARKETS):
        data["history"] = history
        data["commodities"] = {m: p for m, (p, _) in history.items()}
        data["months"] = lab.scored_months(history, feeds.news_dates())
    return data


@st.cache_resource(ttl=6 * 3600, show_spinner="Loading prices for the lab")
def ask_data() -> tuple[dict, dict]:
    """Every market you can type into the lab, and the dates of everything on the calendar."""
    from algo_lab import ask, lab
    curves = {"treasuries": feeds.treasury_history(), "gilts": feeds.gilt_history()}
    series = {m.name: curves[m.curve[0]][m.curve[1]].dropna() for m in ask.MARKETS if m.bond}
    try:
        prices = feeds.yahoo([m.ticker for m in ask.MARKETS if m.ticker], "max")
    except Exception:
        prices = {}
    series |= {m.name: prices[m.ticker].where(lambda x: x > 0).dropna() for m in ask.MARKETS if m.ticker and m.ticker in prices}
    return series, ask.events_from(feeds.news_dates(), {b: feeds.us_auctions(b) for b in lab.BOND_YEARS})


@st.cache_resource(ttl=6 * 3600, show_spinner=False)
def calendar() -> dict:
    """Past news and auctions, without waiting for any prices."""
    from algo_lab import ask, lab
    return ask.events_from(feeds.news_dates(), {b: feeds.us_auctions(b) for b in lab.BOND_YEARS})


@st.cache_resource(ttl=6 * 3600, show_spinner="Running the backtests", max_entries=200)
def adapted(key: str) -> dict:
    """A changed version of a test next to the original. missing names any prices that didn't load."""
    from algo_lab import adapt, adapt_run
    version, data = adapt.load(key), lab_data()
    if version.idea in ("Levels", "Momentum") and "history" not in data:
        return {"missing": "the commodities"}
    series, dates = ask_data() if adapt_run.needs_prices(version) else ({}, calendar())
    if gone := adapt_run.markets_needed(version) - set(series):
        return {"missing": " and ".join(sorted(gone))}
    return adapt_run.compare(version, data, series, dates)


@st.cache_resource(ttl=3600, show_spinner="Loading the newest prices")
def newest() -> tuple[dict, dict, dict]:
    """The same as lab_data and ask_data, with everything up to the last close. Only for following versions from the day they were made."""
    from algo_lab import ask, lab
    data, (gilts, treasuries, _, overnight) = dict(lab_data()), rates()
    old = data["sonia"]
    coming = {b: feeds.us_auctions(b).union(pd.DatetimeIndex(feeds.auction_calendar(b)["date"])) for b in lab.BOND_YEARS}
    data |= {"gilts": gilts, "treasuries": treasuries, "sonia": pd.concat([old, overnight[overnight.index > old.index[-1]]]) if len(overnight) else old,
             "fed_funds": feeds.fed_funds(latest=True), "auctions": coming, "crowd_days": feeds.crowd_days()}
    series = {m.name: data[m.curve[0]][m.curve[1]].dropna() for m in ask.MARKETS if m.bond}
    return data, ask_data()[0] | series, ask.events_from(feeds.news_dates(), coming)


@st.cache_resource(ttl=3600, show_spinner=False, max_entries=200)
def followed(idea: str, key: str, since: str) -> dict:
    """How a version has done since the day it was made. idea is "Typed" for one typed into the lab."""
    import json

    from algo_lab import adapt, adapt_run, ask
    data, series, dates = newest()
    if idea == "Typed":
        rule = ask.load(json.loads(key))
        if {rule.market, *(w.market for w in rule.when if w.market)} - set(series):
            return {}
        return {"yours": adapt_run.score(ask.follow(rule, series, dates, pd.Timestamp(since)))}
    version = adapt.load(key)
    if version.idea in ("Levels", "Momentum") and "history" not in data or adapt_run.markets_needed(version) - set(series):
        return {}
    return adapt_run.follow(version, data, series, dates, pd.Timestamp(since))


@st.cache_resource
def _last_good() -> dict:
    return {}


def _or_last_good(name: str, get):
    """If a download fails, use the last one that worked. It still carries its true times."""
    try:
        got = get()
    except Exception:
        got = {}
    if len(got):
        _last_good()[name] = got
    return _last_good().get(name, {})


@st.cache_data(ttl=3600, show_spinner="Loading prices")
def _paper_history(tickers: list[str]):
    return (_or_last_good(f"daily {tickers}", lambda: feeds.yahoo(tickers, "max")), _or_last_good(f"hourly {tickers}", lambda: feeds.intraday(tickers, "60d", "1h")))


@st.cache_data(ttl=55, show_spinner=False)
def _paper_now(tickers: list[str]):
    return _or_last_good(f"minutes {tickers}", lambda: feeds.intraday(tickers, "5d", "5m"))


@st.cache_data(ttl=600, show_spinner=False)
def movers() -> dict:
    return feeds.movers()


@st.cache_data(ttl=600, show_spinner=False)
def signal_log() -> list[dict]:
    return feeds.signal_log()


@st.cache_data(ttl=12 * 3600, show_spinner=False, max_entries=200)
def forecast(ticker: str) -> dict | None:
    """What analysts say about a company that isn't on the nightly list."""
    from algo_lab import analysts
    try:
        return analysts.read(*feeds.forecast(ticker))
    except Exception:
        return None


@st.cache_data(ttl=3600, show_spinner=False, max_entries=200)
def _find(text: str) -> list[tuple[str, str, str]]:
    return feeds.find(text)


def find(text: str) -> list[tuple[str, str, str]]:
    try:
        return _find(text.strip().lower())
    except Exception:                            # not kept, so it's tried again
        return []


@st.cache_data(ttl=3600, show_spinner=False, max_entries=200)
def share(ticker: str) -> tuple[str, str]:
    return feeds.share(ticker)


def paper_markets(markets: dict, now: pd.Timestamp) -> dict:
    """Each market's closing prices, and its prices through the day, up to now. markets has a Yahoo ticker for each name."""
    from algo_lab import movers, paper
    usual = [t for t in markets.values() if t in paper.MARKETS.values()]
    added = [t for t in markets.values() if t not in usual]
    daily, hourly, minutes = {}, {}, {}
    for group in filter(None, (usual, *([t] for t in added))):               # so adding a share doesn't fetch the others' past again
        past = _paper_history(group)
        daily |= {t: past[0][t] if t.endswith("=F") else movers.tidy(past[0][t]) for t in past[0]}
        hourly |= past[1]
    for group in filter(None, (usual, added)):
        minutes |= _paper_now(group)
    nothing, out = pd.DataFrame({"Open": [], "Close": []}, pd.DatetimeIndex([], tz="UTC"), dtype=float), {}
    for name, t in markets.items():
        if t not in daily or daily[t].count() < 3:             # enough to show. paper.Market says if it's too new for the rule
            continue
        long, short = (x[t] if t in x else nothing for x in (hourly, minutes))
        bars = pd.concat([long[long.index < short.index[0]], short]) if len(short) else long
        out[name] = paper.Market.at(daily[t], bars, now)
    return out


@st.cache_resource(ttl=24 * 3600, show_spinner="Finding the signals", max_entries=8)
def rule_signals(line: float) -> list[dict]:
    """The past signals for "You vs the rule" when the line is somewhere else."""
    from algo_lab import simple
    return feeds.simple_cases() if line == simple.LINE else simple.signals(feeds.simple_prices(), line)


@st.cache_data(ttl=24 * 3600, show_spinner=False, max_entries=200)
def rule_what_if(line: float, cut: float, target: float) -> dict:
    from algo_lab import simple
    return simple.what_if(rule_signals(line), cut, target)


def flow_market():
    """Today's gilt and swap yields, and how they have moved together over the last year."""
    with st.spinner("Loading yields"):
        r = _fresh_rates()
    return flow.market_from_history(r["gilt_curve"], r["swap_curve"])


@st.cache_data(ttl=3600, show_spinner="Running the simulated weeks", max_entries=60)
def _experiment(name: str, settings: tuple, _market, date: str, weeks: int, **how):
    runs = getattr(flow_lab, name)(_market, flow.Params(*settings), weeks=weeks, **how)
    return {k: {f: v for f, v in r.items() if f != "pnl"} for k, r in runs.items()}


def experiment(name: str, p: flow.Params, market, weeks: int, **how) -> dict:
    """Run a flow lab comparison. The same question with the same settings is only run once."""
    return _experiment(name, astuple(p), market, str(market.date), weeks, **how)


def everything():
    """Prices and rates together, fetched side by side on a cold start."""
    from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
    ctx = get_script_run_ctx()
    with st.spinner("Loading markets"), ThreadPoolExecutor(2, initializer=lambda: add_script_run_ctx(None, ctx)) as pool:
        a, b = pool.submit(_prices), pool.submit(_fresh_rates)
        (frame, source), r = a.result(), b.result()
    return frame, source, r["gilt_curve"], r["us_curve"], r["sonia_forwards"], r["sonia"]


@st.cache_data(ttl=3600, show_spinner="Loading its history", max_entries=40)
def _market_history(ticker: str) -> pd.Series:
    return feeds.yahoo([ticker], "max")[ticker].dropna()


def market_history(ticker: str) -> pd.Series:
    """Every close there is for one market. Empty if it isn't loading, and tried again next time."""
    try:
        return _market_history(ticker)
    except Exception:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))


@st.cache_data(ttl=120, show_spinner="Loading prices", max_entries=80)
def _market_minutes(ticker: str, every: str) -> pd.Series:
    # 7d and not 5d, because Yahoo sometimes sends nothing for futures when it's asked for five days
    return feeds.intraday([ticker], "1mo" if every == "1h" else "7d", every)[ticker]["Close"]


def market_minutes(ticker: str, every: str) -> pd.Series:
    """One market's prices through the day, "5m" for a week or "1h" for a month."""
    try:
        return _market_minutes(ticker, every)
    except Exception:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))


@st.cache_data(ttl=6 * 3600, show_spinner=False, max_entries=40)
def _fund_position(code: str) -> pd.Series:
    return feeds.speculators(code)


def fund_position(name: str) -> pd.Series | None:
    """What speculators hold in a commodity each week. None if it isn't published there, or isn't loading."""
    from algo_lab import momentum
    try:
        return _fund_position(momentum.MARKETS[name][0])
    except Exception:
        return None


@st.cache_data(ttl=1800, show_spinner="Loading sectors")
def sectors():
    frame = feeds.yahoo(list(SECTORS) + ["SPY", "RSP"], "2y")
    return frame.rename(columns=SECTORS)


@st.cache_data(ttl=600, show_spinner=False)
def bars(ticker: str, start: str):
    return feeds.yahoo_bars(ticker, start)


@st.cache_data(ttl=300, show_spinner=False)
def last_price(ticker: str):
    frame = feeds.yahoo([ticker], "5d")
    return None if frame.empty else float(frame.iloc[:, 0].dropna().iloc[-1])
