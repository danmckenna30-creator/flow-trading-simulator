"""Market data. Plain Python, no Streamlit, so algos and tests can use it too.

Every function returns data with real dates on it. Nothing here invents a number
when a feed fails: you get older data with its true date, or an empty result.
"""
from __future__ import annotations

import io
import json
import logging
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from .config import INSTRUMENTS, TENORS

log = logging.getLogger(__name__)
DATA = Path(__file__).resolve().parents[1] / "data"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"
BOE = "https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/"
CFTC = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
CALENDAR = "https://home.treasury.gov/system/files/221/Tentative-Auction-Schedule.xml"
HEADERS = {"User-Agent": "Mozilla/5.0"}


# ── Prices ─────────────────────────────────────────────────────────────────

def yahoo(tickers: list[str], period: str = "2y", field: str = "Close") -> pd.DataFrame:
    """Daily prices for many tickers in one request, one column per ticker."""
    import yfinance as yf
    raw = yf.download(tickers, period=period, auto_adjust=True, progress=False, threads=True, group_by="column")
    if raw is None or raw.empty:
        return pd.DataFrame()
    frame = raw[field]
    frame = frame.to_frame(tickers[0]) if isinstance(frame, pd.Series) else frame
    frame.index = pd.to_datetime(frame.index).tz_localize(None).normalize()
    frame = frame.where(frame != 0)                          # a zero is a gap in the data, not a price
    return frame.groupby(level=0).last().dropna(how="all").dropna(axis=1, how="all")


def share(ticker: str) -> tuple[str, str]:
    """A share's name, and what's wrong with it if it can't be used. One of them is always empty."""
    import yfinance as yf
    try:
        info = yf.Ticker(ticker).info
    except Exception:
        info = {}
    if not info.get("shortName"):                # Yahoo often refuses this request, and its search usually still works
        try:
            name = next((n for t, n, _ in find(ticker) if t == ticker.upper()), "")
        except Exception:
            name = ""
        if name:
            return name[:30], ""
        return "", "Couldn't find that one. Check the code on Yahoo Finance. London shares end in .L, like BP.L."
    if info.get("quoteType") not in ("EQUITY", "ETF"):
        return "", "That isn't a share or a fund."
    return " ".join(str(info["shortName"]).split())[:30], ""


def find(text: str) -> list[tuple[str, str, str]]:
    """Shares and funds on Yahoo that match a name or a ticker: (ticker, name, where it's listed)."""
    import yfinance as yf
    out = []
    for x in yf.Search(text, max_results=10, news_count=0).quotes:
        name = " ".join(str(x.get("longname") or x.get("shortname") or "").split())
        if x.get("quoteType") in ("EQUITY", "ETF") and name and x.get("symbol"):
            out.append((str(x["symbol"]).upper(), name[:40], str(x.get("exchDisp") or "")))
    return out[:6]


def intraday(tickers: list[str], period: str, interval: str) -> dict[str, pd.DataFrame]:
    """Open and close through the day for each ticker, by the UTC time each bar starts. Futures can be over an hour behind.

    Since December 2026 Yahoo sends nothing for most US futures if you ask for seven days or less, so ask for "10d" or more.
    """
    import yfinance as yf
    raw = yf.download(tickers, period=period, interval=interval, auto_adjust=True, progress=False, threads=True, group_by="column")
    if raw is None or raw.empty:
        return {}
    raw.index = pd.to_datetime(raw.index, utc=True)
    out = {t: pd.DataFrame({"Open": raw["Open"][t], "Close": raw["Close"][t]}).dropna() for t in raw["Close"]}
    return {t: b for t, b in ((t, b[(b != 0).all(axis=1)]) for t, b in out.items()) if len(b)}


def yahoo_bars(ticker: str, start: str) -> pd.DataFrame:
    """Daily high, low and close since a date, for checking stops and targets.

    Yahoo can send a high and low of zero for a futures day that isn't finished. That isn't a price, so the day is left out until
    it's filled in. It also asks from two weeks earlier than needed, because a short request gets nothing for futures.
    """
    import yfinance as yf
    start = pd.Timestamp(start)
    early = min(start, pd.Timestamp.today().normalize()) - pd.DateOffset(days=14)
    raw = yf.Ticker(ticker).history(start=early.date().isoformat(), auto_adjust=False)
    if raw is None or raw.empty:
        return pd.DataFrame()
    raw.index = pd.to_datetime(raw.index).tz_localize(None).normalize()
    raw = raw.loc[raw.index >= start, ["High", "Low", "Close"]].dropna()
    return raw[(raw != 0).all(axis=1)]


# ── Futures contracts ──────────────────────────────────────────────────────
# A ticker like NG=F is whichever delivery month is nearest. When Yahoo moves on to the next month, yesterday's close is one contract
# and today's price is another. These find the move in one contract.

MONTHS = dict(zip(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), "FGHJKMNQUVXZ"))


def futures_day(tickers: list[str]) -> dict[str, dict]:
    """The latest price of the contract each ticker is on now, that same contract's last close, and the days it could be dated."""
    import yfinance as yf

    def one(ticker):
        try:
            k = yf.Ticker(ticker)
            k.history(period="1mo", auto_adjust=False)
            m = k.history_metadata
            price, change, at = float(m["regularMarketPrice"]), float(m["regularMarketChangePercent"]), m["regularMarketTime"]
            at = pd.Timestamp(at) if not isinstance(at, (int, float)) else pd.Timestamp(at, unit="s", tz="UTC").tz_convert(m["exchangeTimezoneName"])
            if not (np.isfinite(price) and np.isfinite(change)) or price <= 0 or change <= -100:
                return None
            days = {at.tz_localize(None).normalize(), (at + pd.Timedelta(hours=6)).tz_localize(None).normalize()}      # an evening trade belongs to the next day
            return {"price": price, "before": price / (1 + change / 100), "days": sorted(days), "name": str(m.get("shortName") or ""), "exchange": str(m.get("exchangeName") or "")}
        except Exception as e:
            log.warning("No contract details for %s: %s", ticker, type(e).__name__)
            return None

    with ThreadPoolExecutor(8) as pool:
        return {t: r for t, r in zip(tickers, pool.map(one, tickers)) if r}


def close_before(last: float, day: pd.Timestamp, contract: dict | None) -> float | None:
    """The same contract's close before this price. None if the details are for another day, or another price."""
    if not contract or day not in contract["days"] or abs(last / contract["price"] - 1) > 0.02:
        return None
    return contract["before"]


def contract_ticker(ticker: str, contract: dict, today: pd.Timestamp | None = None) -> str | None:
    """The exact contract behind a ticker like NG=F, such as NGG27.NYM for natural gas in February 2027."""
    found = re.search(r"\b(" + "|".join(MONTHS) + r")\b", contract["name"].lower())
    if found and contract["exchange"] in ("NYM", "CMX", "CBT", "CME", "NYB"):
        today = today or pd.Timestamp.today()
        year = today.year + (list(MONTHS).index(found[1]) + 1 < today.month)
        return f"{ticker[:-2]}{MONTHS[found[1]]}{year % 100:02d}.{contract['exchange']}"
    import yfinance as yf
    try:
        return yf.Ticker(ticker).info.get("underlyingSymbol")      # Brent's name leaves the month out. Yahoo sometimes refuses this request
    except Exception:
        return None


def contract_closes(ticker: str, contract: dict) -> tuple[str, pd.Series] | None:
    """The exact contract's name and daily closes. None unless its price matches, so a wrong guess can't get through."""
    exact = contract_ticker(ticker, contract)
    if not exact:
        return None
    closes = yahoo([exact], "3mo")
    if closes.empty or abs(closes.iloc[:, 0].dropna().iloc[-1] / contract["price"] - 1) > 0.005:
        return None
    return exact, closes.iloc[:, 0].dropna()


def fred(series: list[str], start: str = "2005-01-01") -> pd.DataFrame:
    """One request per series, in parallel. Asking for several at once is slower,
    because FRED then ignores the start date and sends everything since 1962."""
    def one(name):
        r = requests.get(FRED, params={"id": name, "cosd": start}, timeout=15)
        r.raise_for_status()
        frame = pd.read_csv(io.StringIO(r.text), na_values=["."], index_col=0, parse_dates=True)
        return frame.iloc[:, 0].astype(float).rename(name)

    with ThreadPoolExecutor(8) as pool:
        frame = pd.concat(pool.map(one, series), axis=1).sort_index()
    frame.index.name = "date"
    return frame.dropna(how="all")


def price_history(period: str = "2y") -> tuple[pd.DataFrame, dict[str, str]]:
    """Closes for every instrument, named, plus where each column came from."""
    try:
        frame = yahoo([i.ticker for i in INSTRUMENTS], period)
    except Exception as e:
        log.warning("Yahoo failed: %s", type(e).__name__)
        frame = pd.DataFrame()
    frame = frame.rename(columns={i.ticker: i.name for i in INSTRUMENTS})
    source = {c: "Yahoo Finance" for c in frame.columns}

    # FRED fills in whole markets Yahoo could not send, and single days it left blank.
    recent = frame.tail(6).iloc[:-1] if len(frame) else frame
    missing = [i for i in INSTRUMENTS if i.fred and i.name not in frame.columns]
    patchy = [i for i in INSTRUMENTS if i.fred and i.name in frame.columns and recent[i.name].isna().any()]
    if missing or patchy:
        years = pd.DateOffset(years=2) if missing else pd.DateOffset(days=14)
        try:
            backup = fred([i.fred for i in missing + patchy], (pd.Timestamp.today() - years).date().isoformat())
            backup = backup.rename(columns={i.fred: i.name for i in missing + patchy})
            frame = frame.combine_first(backup) if len(frame) else backup
            source.update({i.name: "FRED" for i in missing if i.name in backup})
        except Exception as e:
            log.warning("FRED backup failed: %s", type(e).__name__)
    order = [i.name for i in INSTRUMENTS if i.name in frame.columns]
    return frame[order].sort_index(), source


def contract_history() -> dict[str, pd.Series]:
    """Daily closes for each futures contract a trade can be in, kept because Yahoo deletes old ones. scripts/update_contracts.py adds to it."""
    path = DATA / "contracts.csv"
    if not path.exists():
        return {}
    t = pd.read_csv(path, parse_dates=["date"])
    return {c: x.set_index("date")["close"].sort_index() for c, x in t.groupby("contract")}


def contract_bars() -> dict[str, pd.DataFrame]:
    """The same days with their highs and lows, for checking the stops and targets of trade ideas."""
    path = DATA / "contracts.csv"
    if not path.exists():
        return {}
    t = pd.read_csv(path, parse_dates=["date"]).rename(columns={"high": "High", "low": "Low", "close": "Close"})
    return {c: x.set_index("date")[["High", "Low", "Close"]].dropna().sort_index() for c, x in t.groupby("contract")}


def snapshot(prices: pd.DataFrame, today: date | None = None, contracts: dict | None = None) -> pd.DataFrame:
    """Last price, daily move and how unusual that move is, per instrument.

    z is today's move divided by the standard deviation of the previous 60 daily
    moves, so 2 means twice a normal day whatever the market. If a day is missing,
    `days` says how many days the move covers and z allows for it.

    contracts has what futures_day found for each future, or None where it found nothing. Their move is measured on one contract.
    `switched` is True on the day Yahoo changed contract, and `unsure` when that couldn't be checked.
    """
    today = pd.Timestamp(today or date.today())
    rows = []
    for name in prices.columns:
        s = prices[name].dropna()
        if len(s) < 2:
            continue
        moves = s.pct_change().dropna()
        usual = moves.iloc[-61:-1].std() if len(moves) > 20 else np.nan
        change, before, switched, unsure = moves.iloc[-1], s.iloc[-2], False, False
        if contracts and name in contracts:
            same = close_before(s.iloc[-1], s.index[-1], contracts[name])
            unsure = same is None
            if same:
                switched = bool(abs(same / before - 1) > 0.0005)
                change, before = s.iloc[-1] / same - 1, same
        age = len(pd.bdate_range(s.index[-1], today)) - 1
        span = 1 if switched else max(len(pd.bdate_range(s.index[-2], s.index[-1])) - 1, 1)  # more than 1 if a day is missing
        rows.append({"name": name, "last": s.iloc[-1], "change": change * 100,
                     "z": change / (usual * np.sqrt(span)) if usual and usual > 0 else np.nan,
                     "days": span, "date": s.index[-1], "stale": age > 3, "before": before,
                     "switched": switched, "unsure": unsure})
    return pd.DataFrame(rows).set_index("name") if rows else pd.DataFrame(
        columns=["last", "change", "z", "days", "date", "stale", "before", "switched", "unsure"])


# ── Yields ─────────────────────────────────────────────────────────────────

def _stored(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name, index_col="date", parse_dates=True)


def business_days_old(frame: pd.DataFrame) -> int:
    return len(pd.bdate_range(frame.index[-1], pd.Timestamp.today().normalize())) - 1


def _merge(*frames: pd.DataFrame) -> pd.DataFrame:
    """Stack histories. Where two cover the same day, the later argument wins."""
    out = pd.concat([f for f in frames if not f.empty])
    return out[~out.index.duplicated(keep="last")].sort_index()


def us_curve() -> pd.DataFrame:
    """US Treasury constant-maturity yields, in %. Published one business day late."""
    stored = _stored("ust_curve.csv")
    try:
        live = fred(["DGS2", "DGS5", "DGS10", "DGS30"], stored.index[-1].date().isoformat())
        live.columns = TENORS
        return _merge(stored, live.dropna(subset=["2Y", "10Y"]))
    except Exception as e:
        log.warning("FRED yields failed: %s", type(e).__name__)
        return stored


def _boe_sheet(blob: bytes, sheet: str) -> pd.DataFrame:
    """Read one Bank of England curve sheet: dates down, maturity in years across."""
    raw = pd.read_excel(io.BytesIO(blob), sheet_name=sheet, header=None)
    header = raw.index[raw[0].astype(str).str.strip().str.lower() == "years:"][0]
    years = pd.to_numeric(raw.loc[header].iloc[1:], errors="coerce")
    body = raw.loc[header + 1:]
    body = body[body[0].map(lambda v: isinstance(v, (datetime, pd.Timestamp)))]
    frame = body.iloc[:, 1:].apply(pd.to_numeric, errors="coerce")
    frame.columns = [round(float(y), 4) if pd.notna(y) else np.nan for y in years]
    frame.index = pd.DatetimeIndex(pd.to_datetime(body[0].tolist()), name="date")
    return frame.loc[:, frame.columns.notna()].dropna(how="all")


def _boe_zip(name: str, timeout: int, tries: int = 3) -> zipfile.ZipFile:
    for attempt in range(tries):
        try:
            r = requests.get(BOE + name, timeout=timeout, headers=HEADERS)
            r.raise_for_status()
            return zipfile.ZipFile(io.BytesIO(r.content))
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(1 + attempt)


def boe_latest() -> zipfile.ZipFile | None:
    """This month's curves. Gilts and SONIA share one file, so fetch it once."""
    try:
        return _boe_zip("latest-yield-curve-data.zip", 20)
    except Exception as e:
        log.warning("Bank of England download failed: %s", type(e).__name__)
        return None


def _tenors(curve: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({t: curve[float(t[:-1])] for t in TENORS if float(t[:-1]) in curve}).dropna(subset=["2Y", "10Y"])


def gilt_curve(latest: zipfile.ZipFile | None) -> pd.DataFrame:
    """UK nominal gilt spot yields, in %, from the Bank of England.

    History ships with the repo and the current month is fetched live. If a month
    has ended since the stored file was built, the gap is filled from the Bank's
    archive, which is a 40MB download, so run scripts/update_yields.py now and then.
    """
    stored = _stored("gilt_curve.csv")
    if latest is None:
        return stored
    try:
        month = _tenors(_boe_sheet(latest.read("GLC Nominal daily data current month.xlsx"), "4. spot curve"))
    except Exception as e:
        log.warning("Bank of England yields failed: %s", type(e).__name__)
        return stored
    if not month.empty and len(pd.bdate_range(stored.index[-1], month.index[0])) > 7:
        try:
            stored = _merge(stored, gilt_archive(since_2025_only=True))
        except Exception as e:
            log.warning("Bank of England archive failed: %s", type(e).__name__)
    return _merge(stored, month).round(3)


def gilt_archive(since_2025_only: bool = False) -> pd.DataFrame:
    """The Bank's full archive of daily gilt yields. Slow: 40MB."""
    z = _boe_zip("glcnominalddata.zip", 180)
    names = [n for n in z.namelist() if "present" in n or (not since_2025_only and ("2005" in n or "2016" in n))]
    return _merge(*(_tenors(_boe_sheet(z.read(n), "4. spot curve")) for n in sorted(names))).round(3)


SWAP_TENORS = ["2Y", "5Y", "10Y", "25Y"]  # the Bank's swap curve stops at 25 years


def _swap_tenors(curve: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({t: curve[float(t[:-1])] for t in SWAP_TENORS}).dropna()


def swap_curve(latest: zipfile.ZipFile | None) -> pd.DataFrame:
    """SONIA swap yields, in %, from the Bank of England. Stored history plus this month."""
    stored = _stored("swap_curve.csv")
    if latest is None:
        return stored
    try:
        return _merge(stored, _swap_tenors(_boe_sheet(latest.read("OIS daily data current month.xlsx"),
                                                      "4. spot curve"))).round(3)
    except Exception as e:
        log.warning("SONIA swap curve failed: %s", type(e).__name__)
        return stored


def swap_archive() -> pd.DataFrame:
    """The Bank's archive of daily swap yields. Before 2016 it stopped at five years."""
    z = _boe_zip("oisddata.zip", 180)
    names = [n for n in z.namelist() if "2016" in n or "present" in n]
    return _merge(*(_swap_tenors(_boe_sheet(z.read(n), "4. spot curve")) for n in sorted(names))).round(3)


def sonia_forwards(latest: zipfile.ZipFile | None) -> pd.DataFrame:
    """Where the swap market expects SONIA to be, by month ahead, in %.

    Bank of England instantaneous forward OIS curve. Columns are months from today.
    These include a term premium, so they are not a pure rate forecast.
    """
    if latest is None:
        return pd.DataFrame()
    try:
        return _boe_sheet_months(latest.read("OIS daily data current month.xlsx"))
    except Exception as e:
        log.warning("SONIA forwards failed: %s", type(e).__name__)
        return pd.DataFrame()


def _boe_sheet_months(blob: bytes) -> pd.DataFrame:
    """The short-end sheet writes its header as formulas, so number the months."""
    raw = pd.read_excel(io.BytesIO(blob), sheet_name="1. fwds, short end", header=None)
    body = raw[raw[0].map(lambda v: isinstance(v, (datetime, pd.Timestamp)))]
    frame = body.iloc[:, 1:].apply(pd.to_numeric, errors="coerce")
    frame.columns = range(1, frame.shape[1] + 1)
    frame.index = pd.DatetimeIndex(pd.to_datetime(body[0].tolist()), name="date")
    return frame.dropna(how="all")


def sonia_history() -> pd.Series:
    """The overnight rate since December 2004, stored with the app. The algos use it as the cost of borrowing."""
    return _stored("sonia.csv")["sonia"]


def gilt_history() -> pd.DataFrame:
    """Gilt yields since 2005, stored with the app, so a backtest gives the same answer every time."""
    return _stored("gilt_curve.csv")


def treasury_history() -> pd.DataFrame:
    """US Treasury yields since 2005, stored with the app."""
    return _stored("ust_curve.csv")


def treasury_since_1979() -> pd.Series:
    """The 10-year yield alone, going back further, for checks that need the years before 2005."""
    return pd.concat([_stored("ust_10y_early.csv")["10Y"], treasury_history()["10Y"]]).dropna()


def fed_funds(latest: bool = False) -> pd.Series:
    """The US overnight rate, stored with the app. latest adds the newest days if FRED answers."""
    stored = _stored("fed_funds.csv")
    if latest:
        try:
            new = fred(["DFF"], stored.index[-1].date().isoformat()).dropna().set_axis(["fed_funds"], axis=1)
            stored = _merge(stored, new)
        except Exception as e:
            log.warning("Fed funds failed: %s", type(e).__name__)
    return stored["fed_funds"]


def us_auctions(term: str, start: str = "2005-01-01") -> pd.DatetimeIndex:
    """The days the US sold bonds of one length, such as 10Y. Built by scripts/update_auctions.py."""
    table = pd.read_csv(DATA / "us_auctions.csv", parse_dates=["date"])
    return pd.DatetimeIndex(table.loc[(table["term"] == term) & (table["date"] >= start), "date"])


def speculators(code: str) -> pd.Series:
    """Net position of the CFTC's non-commercial group in one market, as a share of all open contracts, each week."""
    long, short, every = "noncomm_positions_long_all", "noncomm_positions_short_all", "open_interest_all"
    r = requests.get(CFTC, timeout=60, params={
        "$select": f"report_date_as_yyyy_mm_dd,{long},{short},{every}", "$where": f"cftc_contract_market_code='{code}'",
        "$order": "report_date_as_yyyy_mm_dd", "$limit": 5000})
    r.raise_for_status()
    t = pd.DataFrame(r.json())
    t.index = pd.to_datetime(t.pop("report_date_as_yyyy_mm_dd"))
    t = t.astype(float)
    held = (t[long] - t[short]) / t[every]
    return held[~held.index.duplicated()].rename("held")


def news_dates() -> pd.DataFrame:
    """Fed decisions, US inflation and US jobs reports, past and scheduled. From the Fed and the Bureau of Labor Statistics.

    planned is False for the Fed's emergency announcements, which nobody could have known about beforehand.
    """
    return pd.read_csv(DATA / "news_dates.csv", parse_dates=["date"])


def crowd_rides() -> pd.DataFrame:
    """What every ride in the crowd test made, up to 2019. Built by scripts/run_crowd.py. window 0 is random days."""
    return pd.read_parquet(DATA / "crowd_rides.parquet")


def simple_cases() -> list[dict]:
    """Past signals for "You vs the rule". Built by scripts/run_simple.py."""
    return json.loads((DATA / "simple_cases.json").read_text())


def simple_prices() -> dict[str, pd.Series]:
    """Commodity prices to the end of 2014, for changing the settings in "You vs the rule"."""
    frame = pd.read_parquet(DATA / "simple_prices.parquet")
    return {m: frame[m].dropna() for m in frame}


def crowd_cases() -> list[dict]:
    """300 past crowds for the practice game. Built by scripts/make_cases.py."""
    return json.loads((DATA / "crowd_cases.json").read_text())


def crowd_live() -> dict:
    """Crowds found since December 2026. scripts/update_crowd.py adds to it every weekday."""
    return json.loads((DATA / "crowd_live.json").read_text())


def forecast(ticker: str) -> tuple[list[float], float]:
    """The average forecast for next year's profit per share, now and 7, 30, 60 and 90 days ago, and how many analysts are in it."""
    import yfinance as yf
    k = yf.Ticker(ticker)
    x = k.eps_trend.loc["+1y"]                   # both of these come from one request
    return [float(x[c]) for c in ("current", "7daysAgo", "30daysAgo", "60daysAgo", "90daysAgo")], float(k.earnings_estimate.loc["+1y", "numberOfAnalysts"])


def signal_log() -> list[dict]:
    """Every signal since December 2026 with the analyst label it had that night. scripts/update_movers.py adds to it."""
    path = DATA / "signals.json"
    return json.loads(path.read_text()) if path.exists() else []


def movers() -> dict:
    """The simple momentum rule on about 1,200 companies. scripts/update_movers.py replaces it every weekday night."""
    return json.loads((DATA / "movers.json").read_text())


def speeds() -> dict:
    """How long companies take to price in big news. scripts/update_movers.py measures it again about once a month."""
    path = DATA / "speed.json"
    return json.loads(path.read_text()) if path.exists() else {"date": None, "groups": {}, "companies": {}}


def crowd_days(path: Path | None = None) -> list[dict]:
    """Every trading day since December 2026: how each share moved, and which had a crowd under each setting."""
    path, out, header = path or DATA / "crowd_days.jsonl", [], None
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        x = json.loads(line)
        if "shares" in x:
            header = x
            continue
        names = header["shares"]
        out.append({"day": x["day"], "moves": {n: v / 100 for n, v in zip(names, x["moves"])}, "crowd": {n: v / 10 for n, v in zip(names, x["crowd"])},
                    "similar": {s: v / 100 for s, v in x["similar"].items()},
                    "found": [{"ticker": names[k], "sector": header["sectors"][k], "size": header["sizes"][k], "fits": fits} for k, fits in x["found"]]})
    return out


def gilt_auctions(low: int = 8, high: int = 12, start: str = "2005-01-01", smallest: float = 1000) -> pd.DatetimeIndex:
    """The days the UK sold ordinary gilts with about ten years left. Built by scripts/read_gilt_auctions.py."""
    t = pd.read_csv(DATA / "gilt_auctions.csv", parse_dates=["date"])
    t = t[t["years"].between(low, high) & (t["date"] >= start) & (t["millions"] >= smallest)]
    return pd.DatetimeIndex(t["date"].unique()).sort_values()


def auction_calendar(term: str = "10Y") -> pd.DataFrame:
    """Ordinary auctions of one length in the US Treasury's own calendar, a few months ahead.

    Each new calendar drops the old dates, so the stored copy is kept and the new one replaces
    only the stretch it covers. If the download fails, the stored copy is used as it is.
    """
    path = DATA / "us_auction_calendar.csv"
    stored = pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame({"date": pd.to_datetime([])})
    if "term" in stored:
        stored = stored.loc[stored["term"] == term, ["date"]].reset_index(drop=True)
    try:
        r = requests.get(CALENDAR, timeout=20, headers=HEADERS)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        rows = [{e.tag: e.text for e in row} for row in root.iter("AuctionCalendarDate")]
        dates = pd.to_datetime([w["AuctionDate"] for w in rows if w.get("SecurityTermWeekYear") == f"{term[:-1]}-Year" and w.get("TIPS") == "N"
                                and w.get("FloatingRate") != "Y"])
        first, last = pd.Timestamp(root.findtext("StartDate")), pd.Timestamp(root.findtext("EndDate"))
        kept = stored["date"][(stored["date"] < first) | (stored["date"] > last)]
        return pd.DataFrame({"date": sorted({*kept, *dates})})
    except Exception as e:
        log.warning("Auction calendar failed: %s", type(e).__name__)
        return stored


def fund_positions() -> pd.DataFrame:
    """What big money managers held each week in seven futures markets, next to what each type
    of trend fund should have held. Built by scripts/update_positions.py from CFTC reports."""
    table = pd.read_csv(DATA / "fund_positions.csv", parse_dates=["date"], index_col="date")
    return table.rename(columns={c: int(c) for c in table.columns if c.isdigit()}).reset_index()


def sonia() -> pd.Series:
    """The overnight rate itself, from the Bank of England via FRED."""
    start = (pd.Timestamp.today() - pd.DateOffset(years=2)).date().isoformat()
    try:
        return fred(["IUDSOIA"], start).iloc[:, 0].dropna()
    except Exception as e:
        log.warning("SONIA failed: %s", type(e).__name__)
        return pd.Series(dtype=float)
