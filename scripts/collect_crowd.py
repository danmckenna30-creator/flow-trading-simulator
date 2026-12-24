"""Collect everything the crowd test needs. About 20 minutes the first time. It carries on where it left off.

    python scripts/collect_crowd.py ~/crowd_data

Off-exchange trading is from FINRA, filings are from the SEC, and prices are from Yahoo. The company
lists in data/share_lists.csv are from old versions of Wikipedia's index pages, one for each July.
None of the raw data is kept in the repo.
"""
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import crowd  # noqa: E402
from terminal import feeds  # noqa: E402

FINRA = "https://cdn.finra.org/equity/regsho/daily/{}{:%Y%m%d}.txt"
SEC = "https://data.sec.gov/submissions/"
ONE_FILE = pd.Timestamp("2018-08-01")       # from here FINRA puts every venue in one file
NEWS = {"8-K", "8-K/A", "10-Q", "10-K"}
TOO_MANY = 25                               # big banks file thousands of notes. Leave them out
session = requests.Session()
session.headers["User-Agent"] = "macro-finance-terminal student research"


# ── Off-exchange trading ───────────────────────────────────────────────────

def read_day(text: str) -> pd.Series:
    """One FINRA file: how many shares of each company traded off the exchanges."""
    rows = [line.split("|") for line in text.splitlines()]
    if not rows or "TotalVolume" not in rows[0]:
        return pd.Series(dtype=float)
    name, total = rows[0].index("Symbol"), rows[0].index("TotalVolume")
    table = pd.DataFrame([(r[name], r[total]) for r in rows[1:] if len(r) > total], columns=["share", "total"])
    return pd.to_numeric(table.set_index("share")["total"], errors="coerce").dropna()


def trading(folder: Path, days=None):
    """Every day since 2010, or just the days asked for."""
    folder.mkdir(parents=True, exist_ok=True)
    if days is None:
        days = pd.bdate_range("2010-01-04", pd.Timestamp.today().normalize() - pd.offsets.BDay(1))

    def one(day):
        path = folder / f"{day:%Y%m%d}.pkl"
        if path.exists():
            return
        parts = []
        for venue in ("CNMSshvol",) if day >= ONE_FILE else ("FNSQshvol", "FNYXshvol", "FNQCshvol"):
            r = session.get(FINRA.format(venue, day), timeout=30)
            if r.ok:
                parts.append(read_day(r.text))
        if parts:
            pd.concat(parts).groupby(level=0).sum().astype("float32").to_pickle(path)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, days))


# ── Filings ────────────────────────────────────────────────────────────────

def filings(folder: Path, numbers):
    """The date of every news filing, and the tickers each company uses today. The SEC allows ten requests a second."""
    folder.mkdir(parents=True, exist_ok=True)
    lock, free = threading.Lock(), [0.0]

    def get(name):
        with lock:
            time.sleep(max(free[0] - time.time(), 0))
            free[0] = time.time() + 0.15
        r = session.get(SEC + name, timeout=40)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    def one(number):
        path = folder / f"{number}.json"
        if path.exists():
            return
        found = get(f"CIK{number:010d}.json")
        old = [f["name"] for f in found["filings"]["files"] if f["filingTo"] >= "2010-01-01"] if found else []
        days = None
        if found and len(old) <= TOO_MANY:
            pages = [found["filings"]["recent"], *(p for p in map(get, old) if p)]
            days = [d for p in pages for d, form in zip(p["filingDate"], p["form"]) if form in NEWS]
        path.write_text(json.dumps({"tickers": found["tickers"] if found else [], "name": found["name"] if found else None, "days": days}))

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, numbers))


# ── Prices ─────────────────────────────────────────────────────────────────

def prices(path: Path, tickers):
    import yfinance as yf
    if path.exists():
        return
    parts = [yf.download(tickers[i:i + 60], start="2009-06-01", auto_adjust=True, actions=True, progress=False)
             for i in range(0, len(tickers), 60)]
    pd.concat([p[["Close", "Volume", "Stock Splits"]] for p in parts], axis=1).to_pickle(path)


# ── Joining it up ──────────────────────────────────────────────────────────

def ticker_now(old: str, company: dict | None) -> str | None:
    """The company's ticker today. None if it no longer trades, because its old ticker may belong to someone else now."""
    current = [t.replace(".", "-") for t in (company or {}).get("tickers", []) if "-P" not in t]
    old = old.replace(".", "-")
    return old if old in current else current[0] if current else None


def join(lists: pd.DataFrame, companies: dict, raw: pd.DataFrame, daily: Path) -> dict:
    close, volume, splits = (raw[k].loc[:, ~raw[k].columns.duplicated()].astype(float) for k in ("Close", "Volume", "Stock Splits"))
    days = close.index[(close.index >= "2010-01-04") & (close.notna().sum(axis=1) > 200)]
    lists = lists[[bool((companies.get(n) or {}).get("days")) for n in lists["cik"]]]
    lists = lists[lists["now"].isin(close.columns[close.notna().any()])]
    keys = sorted(lists["now"].unique())
    close, volume = close.loc[days, keys].where(lambda x: x > 0), volume.loc[days, keys]

    blank = pd.DataFrame(index=days, columns=keys, dtype=object)
    then, size, allowed = blank.copy(), blank.fillna(""), pd.DataFrame(False, days, keys)
    for year, group in lists.groupby("year"):                    # each July's list lasts until the next one
        span = (days >= f"{year}-07-01") & (days < f"{year + 1}-07-01")
        for old, now, kind in zip(group["ticker"], group["now"], group["size"]):
            then.loc[span, now], size.loc[span, now], allowed.loc[span, now] = old, kind, True
    then = then.bfill().ffill()

    off = pd.DataFrame(np.nan, days, keys)
    for day in days:
        path = daily / f"{day:%Y%m%d}.pkl"
        if path.exists():
            found = pd.read_pickle(path)
            names = [n.replace(".", "/") if n not in found.index and n.replace(".", "/") in found.index else n for n in then.loc[day]]
            off.loc[day] = found.reindex(names).to_numpy()
    split = splits.loc[days, keys].replace(0, 1).fillna(1)       # put old share counts in today's shares, like Yahoo does
    off *= split[::-1].cumprod()[::-1].shift(-1).fillna(1)

    number, sector = lists.groupby("now")["cik"].last(), lists.sort_values("year", kind="stable").groupby("now")["sector"].last()
    filed = pd.DataFrame({k: crowd.filing_days(days, companies[number[k]]["days"]) for k in keys}, days)
    return {"close": close, "vol": volume, "off": off, "filed": filed, "allowed": allowed, "size": size,
            "sector": sector.reindex(keys).replace("Telecommunication", "Communication Services")}


def main(folder: Path):
    lists = pd.read_csv(feeds.DATA / "share_lists.csv").dropna(subset=["cik"])
    lists["cik"] = lists["cik"].astype(int)
    trading(folder / "trading")
    filings(folder / "filings", sorted(lists["cik"].unique()))
    companies = {int(p.stem): json.loads(p.read_text()) for p in (folder / "filings").glob("*.json")}
    lists["now"] = [ticker_now(t, companies.get(n)) for t, n in zip(lists["ticker"], lists["cik"])]
    prices(folder / "prices.pkl", sorted(lists["now"].dropna().unique()))
    pd.to_pickle(join(lists, companies, pd.read_pickle(folder / "prices.pkl"), folder / "trading"), folder / "tables.pkl")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
