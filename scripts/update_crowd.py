"""Look for new crowds and follow the old ones. Runs every weekday on GitHub, after the US market closes.

    python scripts/update_crowd.py

It only looks for crowds from the last few trading days, and never changes one it has already written down. So the
history of data/crowd_live.json shows that each was found at the time.
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import crowd, judge, running  # noqa: E402
from scripts import collect_crowd as collect  # noqa: E402
from scripts.make_cases import case, lines, tidy  # noqa: E402
from scripts.run_crowd import signal  # noqa: E402
from terminal import feeds  # noqa: E402

STORE = feeds.DATA / "crowd_live.json"
BEST = {"window": 21, "climb": 0.0, "crowd": 3.0}       # the version the algo lab runs live, with in and out
LOOK_BACK = 5                                           # trading days, in case the job misses one
FOLLOW = crowd.LONGEST + 5
ENOUGH = 0.8                                            # of the shares have to load, or the day is skipped


def load(lists: pd.DataFrame, folder: Path) -> dict:
    """The last year of prices and the last few months of off-exchange trading for today's members."""
    import yfinance as yf
    tickers = sorted(lists["now"].unique())
    parts = [yf.download(tickers[i:i + 60], period="1y", auto_adjust=True, actions=True, progress=False) for i in range(0, len(tickers), 60)]
    raw = pd.concat([p[["Close", "Volume", "Stock Splits"]] for p in parts if len(p)], axis=1, sort=True)
    raw.index = pd.to_datetime(raw.index).tz_localize(None)
    days = raw.index[raw["Close"].notna().sum(axis=1) > ENOUGH * len(tickers)]
    collect.trading(folder, days[-90:])
    days = days[days <= max(pd.Timestamp(p.stem) for p in folder.glob("*.pkl"))]       # stop at the newest day both have
    keys = [t for t in tickers if raw["Close"].get(t) is not None and raw["Close"][t].notna().any()]
    if len(keys) < ENOUGH * len(tickers):
        raise SystemExit(f"Only {len(keys)} of {len(tickers)} shares loaded, so nothing was changed.")
    close, volume, split = (raw[k].loc[days, keys].astype(float) for k in ("Close", "Volume", "Stock Splits"))
    old = lists.drop_duplicates("now").set_index("now").reindex(keys)
    off = pd.DataFrame(np.nan, days, keys)
    for day in days[-90:]:
        path = folder / f"{day:%Y%m%d}.pkl"
        if path.exists():
            found = pd.read_pickle(path)
            off.loc[day] = found.reindex([k.replace("-", "/") for k in keys]).fillna(found.reindex(keys)).to_numpy()
    off *= split.replace(0, 1).fillna(1)[::-1].cumprod()[::-1].shift(-1).fillna(1)
    size = pd.DataFrame(np.tile(old["size"].to_numpy(), (len(days), 1)), days, keys)
    return {"close": close.where(close > 0), "vol": volume, "off": off, "filed": pd.DataFrame(False, days, keys),
            "allowed": pd.DataFrame(True, days, keys), "size": size, "sector": old["sector"], "cik": old["cik"], "name": {}}


def find(data: dict, how: dict, folder: Path) -> list[tuple[int, int]]:
    """New crowds from the last few days. Filings are only checked for shares that have already climbed with a crowd."""
    s = signal(data, **how)
    newest = range(len(data["close"]) - LOOK_BACK, len(data["close"]))
    maybe = (s["big"] & s["crowd"]).iloc[-LOOK_BACK:].any()
    shares = maybe.index[maybe]
    collect.filings(folder, sorted({int(data["cik"][k]) for k in shares}))
    checked = []
    for k in shares:
        company = json.loads((folder / f"{int(data['cik'][k])}.json").read_text())
        if company["days"] is not None:
            data["name"][k] = company["name"]
            data["filed"][k] = crowd.filing_days(data["close"].index, company["days"])
            checked.append(k)
    s = signal(data, **how)
    fire = (s["big"] & s["quiet"] & s["crowd"])[checked]
    return [(day, data["close"].columns.get_loc(k)) for k in checked for day in newest if fire[k].iloc[day]]


def add(book: list[dict], found, data: dict, other, multiple, frozen: pd.Timestamp | None = None):
    """Write down each new crowd once. A share can't come back until its last one is finished."""
    index = data["close"].index
    for day, k in sorted(found):
        ticker, when = data["close"].columns[k], index[day]
        last = max((pd.Timestamp(c["day"]) for c in book if c["ticker"] == ticker), default=None)
        if (frozen is not None and when <= frozen) or (last is not None and len(index[(index > last) & (index <= when)]) < crowd.LONGEST + crowd.MONTH):
            continue
        if data["close"].iloc[max(day - judge.BEFORE, 0): day + 1, k].isna().any() or day < judge.BEFORE:
            continue
        c = case(data, other, multiple, day, k, 0)
        book.append(c | {"ticker": ticker, "name": tidy(data["name"].get(ticker) or ticker), "start": judge.BEFORE, "days": [str(d.date()) for d in index[day - judge.BEFORE: day + 1]]})


def follow(book: list[dict], data: dict, other):
    """Add the newest prices to every crowd still being followed. Old ones are left exactly as they were."""
    index = data["close"].index
    for c in book:
        if len(c["days"]) - 1 - c["start"] >= FOLLOW or c["ticker"] not in data["close"]:
            continue
        last = pd.Timestamp(c["days"][-1])
        if last not in index:
            continue
        at, price = index.get_loc(last), data["close"][c["ticker"]].ffill().to_numpy()
        peers = other[:, data["close"].columns.get_loc(c["ticker"])]
        for day in range(at + 1, len(index)):
            c["days"].append(str(index[day].date()))
            c["price"].append(round(float(price[day] / price[day - 1] * c["price"][-1]), 3))
            c["similar"].append(round(float(peers[day] / peers[day - 1] * c["similar"][-1]), 3))


def main():
    lists = pd.read_csv(feeds.DATA / "share_lists.csv").dropna(subset=["cik"])
    lists = lists[lists["year"] == lists["year"].max()].assign(now=lambda t: t["ticker"].str.replace(".", "-"))
    store = json.loads(STORE.read_text()) if STORE.exists() else {"game": [], "best": []}
    with tempfile.TemporaryDirectory() as folder:
        data = load(lists, Path(folder) / "trading")
        other, multiple = lines(data)
        follow(store["game"], data, other)
        follow(store["best"], data, other)
        add(store["game"], find(data, judge.SIGNAL, Path(folder) / "filings"), data, other, multiple)
        add(store["best"], find(data, BEST, Path(folder) / "filings"), data, other, multiple, running.FROZEN)
    store["newest"] = str(data["close"].index[-1].date())
    store["shares"] = data["close"].shape[1]
    STORE.write_text(json.dumps(store, separators=(",", ":")) + "\n")
    print(store["newest"], store["shares"], "shares,", len(store["game"]), "crowds in the game,", len(store["best"]), "in the best version")


if __name__ == "__main__":
    main()
