"""Cached versions of the feeds, shared by every page and visitor."""
import functools
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple

import pandas as pd
import streamlit as st

from . import detail, feeds, flow, flow_lab
from . import rates as R
from . import releases as X
from .config import INSTRUMENTS, MARKET_PAGES, SECTORS


# ── When a download fails ──────────────────────────────────────────────────

@st.cache_resource
def _last_good() -> dict:
    return {}


@st.cache_resource
def _failed_at() -> dict:
    return {}


def _or_last_good(kind: str, tickers: list[str], get) -> dict:
    """What get sends for each ticker. Any it leaves out keep the last data that did arrive, which still carries its true times."""
    try:
        got = get()
        got = {t: got[t].dropna() for t in got if len(got[t].dropna())}
    except Exception:
        got = {}
    kept = _last_good()
    kept.update({(kind, t): x for t, x in got.items()})
    kept["failed"] = (kept.get("failed", set()) | {(kind, t) for t in tickers}) - {(kind, t) for t in got}
    return {t: kept[kind, t] for t in tickers if (kind, t) in kept}


def _all_arrived(kind: str, tickers: list[str]) -> bool:
    """Whether the last try for these got every one, so nothing is running on older data."""
    return not {(kind, t) for t in tickers} & _last_good().get("failed", set())


def _again(good, wait: int = 300):
    """Keep a good answer for as long as usual, but ask again after a few minutes if it came back with something missing."""
    def wrap(cached):
        @functools.wraps(cached)
        def run(*args):
            got, key, tried = cached(*args), (cached.__name__, repr(args)), _failed_at()
            if good(got, *args):
                tried.pop(key, None)
            elif time.time() - tried.setdefault(key, time.time()) > wait:
                cached.clear(*args)
                got, tried[key] = cached(*args), time.time()
            return got
        run.clear = cached.clear
        return run
    return wrap


# ── Prices and rates ───────────────────────────────────────────────────────

EARLIER = "an earlier download"


@st.cache_data(ttl=600, show_spinner=False)
def _prices():
    """Every front page market. One that didn't arrive this time keeps its last good prices, and its source says so."""
    frame, source = feeds.price_history()
    kept, wanted = _last_good(), [i.name for i in INSTRUMENTS]
    kept.update({("front", n): frame[n].dropna() for n in frame if frame[n].notna().any()})
    old = {n: kept["front", n] for n in wanted if ("front", n) in kept and (n not in frame or frame[n].isna().all())}
    if old:
        frame = pd.concat([frame.drop(columns=[n for n in old if n in frame]), pd.DataFrame(old)], axis=1).sort_index()
        frame, source = frame[[n for n in wanted if n in frame]], source | {n: EARLIER for n in old}
    return frame, source


@_again(lambda got, tickers: len(got) == len(tickers), 120)
@st.cache_data(ttl=600, show_spinner=False)
def futures_day(tickers: list[str]) -> dict:
    return feeds.futures_day(tickers)


@_again(lambda got: len(got) == 3)
@st.cache_data(ttl=1800, show_spinner=False)
def podcasts() -> dict:
    """The newest episode of each podcast. One that fails keeps the last one that loaded."""
    from . import podcasts as shows
    kept = _last_good()
    kept["podcasts"] = kept.get("podcasts", {}) | shows.episodes()
    return kept["podcasts"]


@_again(lambda got, key: len(got) == len(X.BY_KEY[key].numbers) and _all_arrived("release", list(got)))
@st.cache_data(ttl=1800, show_spinner="Loading past results")
def release_results(key: str) -> dict[str, pd.Series]:
    """A release's past figures, by the source's code. One that fails keeps the last ones that loaded."""
    numbers = X.BY_KEY[key].numbers

    def each(n):
        try:
            return X.results(n)
        except Exception:
            return pd.Series(dtype=float)

    def get():
        with ThreadPoolExecutor(4) as pool:
            return dict(zip([n.code for n in numbers], pool.map(each, numbers)))

    return _or_last_good("release", [n.code for n in numbers], get)


@st.cache_data(ttl=600, show_spinner=False)
def release_dates() -> pd.DataFrame:
    return X.dates()


def contracts() -> dict:
    """The contract behind each future on the front page, by market name. None where it couldn't be found."""
    futures = {i.name: i.ticker for i in INSTRUMENTS if i.ticker.endswith("=F")}
    found = futures_day(list(futures.values()))
    return {name: found.get(t) for name, t in futures.items()}


def close_before(ticker: str, last: float, at: pd.Timestamp) -> float | None:
    """The close before this price in the same contract. None if it isn't a future or can't be checked."""
    if not ticker.endswith("=F"):
        return None
    return feeds.close_before(last, at.tz_convert("America/New_York").tz_localize(None).normalize(), futures_day([ticker]).get(ticker))


def snapshot(prices: pd.DataFrame) -> pd.DataFrame:
    """feeds.snapshot, with each future's move measured on one contract."""
    return feeds.snapshot(prices, contracts=contracts())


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


@_again(lambda got, code: got is not None and _all_arrived("fred", [code]))
@st.cache_data(ttl=3600, show_spinner="Loading")
def fred_line(code: str) -> pd.Series | None:
    """One series from FRED, since 2005. If it fails, the last one that loaded. None if there isn't one."""
    return _or_last_good("fred", [code], lambda: feeds.fred([code])).get(code)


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


@_again(lambda got, markets: len(got) == len(markets) and _all_arrived("daily", [t for _, t in markets.values()]))
@st.cache_data(ttl=6 * 3600, show_spinner="Loading commodity prices and fund positions")
def commodity_history(markets: dict):
    """Every price and weekly fund position for each market. A market with either one missing is left out."""
    with ThreadPoolExecutor(8) as pool:
        frame = pool.submit(feeds.yahoo, [t for _, t in markets.values()], "max")
        funds = {m: pool.submit(feeds.speculators, code) for m, (code, _) in markets.items()}
    prices = _or_last_good("daily", [t for _, t in markets.values()], frame.result)
    return {m: (prices[t], funds[m].result()) for m, (_, t) in markets.items() if t in prices and funds[m].exception() is None}


@_again(lambda got: "history" in got)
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


def _all_typed(got) -> bool:
    from algo_lab import ask
    return {m.name for m in ask.MARKETS} <= set(got[0]) and _all_arrived("daily", [m.ticker for m in ask.MARKETS if m.ticker])


@_again(_all_typed)
@st.cache_resource(ttl=6 * 3600, show_spinner="Loading prices for the lab")
def ask_data() -> tuple[dict, dict]:
    """Every market you can type into the lab, and the dates of everything on the calendar."""
    from algo_lab import ask, lab
    curves = {"treasuries": feeds.treasury_history(), "gilts": feeds.gilt_history()}
    series = {m.name: curves[m.curve[0]][m.curve[1]].dropna() for m in ask.MARKETS if m.bond}
    wanted = [m.ticker for m in ask.MARKETS if m.ticker]
    prices = _or_last_good("daily", wanted, lambda: feeds.yahoo(wanted, "max"))
    series |= {m.name: prices[m.ticker].where(lambda x: x > 0).dropna() for m in ask.MARKETS if m.ticker and m.ticker in prices}
    return series, ask.events_from(feeds.news_dates(), {b: feeds.us_auctions(b) for b in lab.BOND_YEARS})


@st.cache_resource(ttl=6 * 3600, show_spinner=False)
def calendar() -> dict:
    """Past news and auctions, without waiting for any prices."""
    from algo_lab import ask, lab
    return ask.events_from(feeds.news_dates(), {b: feeds.us_auctions(b) for b in lab.BOND_YEARS})


@_again(lambda got, key: "missing" not in got)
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


@_again(lambda got, tickers: _all_arrived("daily", tickers) and _all_arrived("hourly", tickers))
@st.cache_data(ttl=3600, show_spinner="Loading prices")
def _paper_history(tickers: list[str]):
    return (_or_last_good("daily", tickers, lambda: feeds.yahoo(tickers, "max")), _or_last_good("hourly", tickers, lambda: feeds.intraday(tickers, "60d", "1h")))


@st.cache_data(ttl=55, show_spinner=False)
def _paper_now(tickers: list[str]):
    return _or_last_good("minutes", tickers, lambda: feeds.intraday(tickers, "10d", "5m"))      # five days gets nothing for US futures


def _one_line(long: pd.DataFrame, short: pd.DataFrame) -> pd.DataFrame:
    """Hourly prices, with five-minute ones wherever there are any. If the five-minute ones stopped arriving, the hourly ones carry on after them."""
    return pd.concat([long[long.index < short.index[0]], short, long[long.index > short.index[-1]]]) if len(short) else long


@st.cache_data(ttl=600, show_spinner=False)
def movers() -> dict:
    return feeds.movers()


@st.cache_data(ttl=600, show_spinner=False)
def speeds() -> dict:
    return feeds.speeds()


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


@_again(lambda got, names: _all_arrived("daily", names) and _all_arrived("hourly", names))
@st.cache_data(ttl=3600, show_spinner="Loading prices")
def _contract_past(names: list[str]):
    return (_or_last_good("daily", names, lambda: feeds.yahoo(names, "3mo")), _or_last_good("hourly", names, lambda: feeds.intraday(names, "60d", "1h")))


@_again(lambda got, names: _all_arrived("minutes", names), 60)
@st.cache_data(ttl=300, show_spinner=False)
def _contract_now(names: list[str]):
    """Kept for five minutes, because Yahoo only updates these about once an hour."""
    return _or_last_good("minutes", names, lambda: feeds.intraday(names, "10d", "5m"))


def _held(futures: list[str], now: pd.Timestamp) -> dict:
    """The real contract behind each future. None for any that can't be followed right now."""
    from algo_lab import contracts
    names = [c for t in futures for c in contracts.needed(t, now)]
    if not names:
        return {}
    closes, (daily, hourly), minutes = feeds.contract_history(), _contract_past(names), _contract_now(names)
    for c, x in daily.items():
        closes[c] = pd.concat([closes[c][closes[c].index < x.index[0]], x]) if c in closes else x
    nothing = pd.DataFrame({"Open": [], "Close": []}, pd.DatetimeIndex([], tz="UTC"), dtype=float)
    bars = {c: _one_line(hourly.get(c, nothing), minutes.get(c, nothing)) for c in names}
    out = {}
    for t in futures:
        try:
            out[t] = contracts.follow(t, closes, bars, now)
        except Exception:
            out[t] = None
    return out


@st.cache_data(ttl=55, show_spinner=False)
def _fund_minutes(funds: list[str]):
    return _or_last_good("minutes", funds, lambda: feeds.intraday(funds, "10d", "5m"))


def estimate(ticker: str, real: pd.Series) -> dict | None:
    """Where a future probably is now, from its last real prices and a fund that follows it. Only ever for looking at."""
    from algo_lab import estimate as guess
    fund = guess.FUNDS.get(ticker)
    if not fund:
        return None
    try:
        return guess.guess(real, _fund_minutes(list(guess.FUNDS.values()))[fund]["Close"], pd.Timestamp.now(tz="UTC"))
    except Exception:
        return None


def paper_markets(markets: dict, now: pd.Timestamp) -> dict:
    """Each market's closing prices, and its prices through the day, up to now. markets has a Yahoo ticker for each name."""
    from algo_lab import contracts, movers, paper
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
        out[name] = paper.Market.at(daily[t], _one_line(long, short), now)
    held = _held([t for name, t in markets.items() if name in out and t in contracts.LISTED], now)
    for name in out:
        if markets[name] in contracts.LISTED:
            out[name].held = held.get(markets[name])
            out[name].lost = out[name].held is None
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
    with st.spinner("Loading markets"), ThreadPoolExecutor(3, initializer=lambda: add_script_run_ctx(None, ctx)) as pool:
        a, b, _ = pool.submit(_prices), pool.submit(_fresh_rates), pool.submit(contracts)       # contracts is kept for the pages to use
        (frame, source), r = a.result(), b.result()
    return frame, source, r["gilt_curve"], r["us_curve"], r["sonia_forwards"], r["sonia"]


@st.cache_data(ttl=3600, show_spinner="Loading its history", max_entries=80)
def _market_history(ticker: str) -> pd.Series:
    return feeds.yahoo([ticker], "max")[ticker].dropna()


def market_history(ticker: str) -> pd.Series:
    """Every close there is for one market. Empty if it isn't loading, and tried again next time."""
    try:
        return _market_history(ticker)
    except Exception:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))


@st.cache_data(ttl=600, show_spinner=False, max_entries=60)
def _newest(ticker: str) -> pd.Series:
    return feeds.yahoo([ticker], "5d")[ticker].dropna()


def newest_closes(name: str) -> pd.Series:
    """The last few closes, newer than the long history. From the front page's prices if it's there, so the two agree."""
    try:
        front = _prices()[0]
        return front[name].dropna() if name in front else _newest(MARKET_PAGES[name].ticker)
    except Exception:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))


def line(name: str) -> pd.Series:
    """Every day there is for anything that has a page: closes for a market, or the level of a yield. Empty if it isn't loading."""
    if name in MARKET_PAGES:
        return detail.joined(market_history(MARKET_PAGES[name].ticker), newest_closes(name))
    r = R.RATES[name]
    uk, us, _, _ = rates() if not r.fred else (None,) * 4
    return R.series(r, uk, us, fred_line(r.fred) if r.fred else None)


@st.cache_data(ttl=120, show_spinner="Loading prices", max_entries=80)
def _market_minutes(ticker: str, every: str) -> pd.Series:
    return feeds.intraday([ticker], "1mo" if every == "1h" else "10d", every)[ticker]["Close"]


@st.cache_data(ttl=3600, show_spinner=False, max_entries=40)
def _exact_contract(ticker: str, name: str, _contract: dict):
    return feeds.contract_closes(ticker, _contract)


def exact_contract(ticker: str) -> tuple[str, pd.Series] | None:
    """The delivery month a future is on now: its own ticker and its daily closes. None if it isn't a future or can't be matched."""
    contract = futures_day([ticker]).get(ticker) if ticker.endswith("=F") else None
    try:
        return _exact_contract(ticker, contract["name"], contract) if contract else None
    except Exception:
        return None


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


@st.cache_data(ttl=600, show_spinner=False)
def contract_bars(contract: str) -> pd.DataFrame:
    """One futures contract's daily highs, lows and closes. Days Yahoo has deleted come from data/contracts.csv."""
    kept = feeds.contract_bars().get(contract, pd.DataFrame())
    try:
        got = feeds.yahoo_bars(contract, (pd.Timestamp.today().normalize() - pd.DateOffset(months=6)).date().isoformat())
    except Exception:
        got = pd.DataFrame()
    both = pd.concat([x for x in (kept, got) if len(x)]) if len(kept) or len(got) else kept
    return both[~both.index.duplicated(keep="last")].sort_index() if len(both) else both


@st.cache_data(ttl=300, show_spinner=False)
def last_price(ticker: str):
    frame = feeds.yahoo([ticker], "1mo")
    return None if frame.empty else float(frame.iloc[:, 0].dropna().iloc[-1])
