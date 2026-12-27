"""Run the simple momentum rule on every company in the S&P 500, S&P 400, FTSE 100 and FTSE 250. Runs each weekday night on GitHub.

    python scripts/update_movers.py

Saves data/movers.json. If too few prices load, the last one is kept, with its real date.
"""
import io
import json
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import movers  # noqa: E402
from terminal import feeds  # noqa: E402

STORE = feeds.DATA / "movers.json"
WIKI = "https://en.wikipedia.org/wiki/"
HEADERS = {"User-Agent": "MacroFinanceTerminal/1.0 (https://github.com/danmckenna30-creator/flow-trading-simulator)"}
LISTS = {"S&P 500": ("List_of_S%26P_500_companies", "Symbol", "Security", 480), "S&P 400": ("List_of_S%26P_400_companies", "Symbol", "Security", 380),
         "FTSE 100": ("FTSE_100_Index", "Ticker", "Company", 95), "FTSE 250": ("FTSE_250_Index", "Ticker", "Company", 230)}
ENOUGH = 0.8           # of the companies have to load
BATCH = 100


def yahoo_code(ticker: str, index: str) -> str:
    code = str(ticker).strip().upper().rstrip(".").replace(".", "-").replace(" ", "")
    return code + ".L" if index.startswith("FTSE") else code


def table(html: str, code: str, name: str, least: int) -> pd.DataFrame:
    """The members table on an index's page. The page has others, so it's the one with the right columns and enough rows."""
    for t in pd.read_html(io.StringIO(html)):
        if code in t.columns and name in t.columns and len(t) >= least:
            return t[[code, name]].dropna().astype(str)
    raise ValueError("no members table")


def companies(old: dict) -> dict[str, list[str]]:
    """Name and index for each Yahoo code. If a list doesn't load, yesterday's members of it are used."""
    out = {}
    for index, (page, code, name, least) in LISTS.items():
        try:
            r = requests.get(WIKI + page, headers=HEADERS, timeout=30)
            r.raise_for_status()
            found = {yahoo_code(t, index): [" ".join(n.split())[:40], index] for t, n in table(r.text, code, name, least).itertuples(index=False)}
        except Exception as e:
            print(f"{index} list failed ({type(e).__name__}), so the last one was used.")
            found = {t: [x["name"], x["index"]] for t, x in old.items() if x["index"] == index}
        out |= {t: x for t, x in found.items() if t not in out}
    return out


def prices(tickers: list[str]) -> dict[str, pd.Series]:
    out = {}
    for attempt in range(2):                                # Yahoo sometimes drops a few, so ask for those again
        left = [t for t in tickers if t not in out]
        for i in range(0, len(left), BATCH):
            try:
                frame = feeds.yahoo(left[i:i + BATCH], "10y")
            except Exception as e:
                print(f"A batch failed: {type(e).__name__}")
                continue
            out |= {t: frame[t].dropna() for t in frame}
            time.sleep(1)
    return out


def build(who: dict[str, list[str]], price: dict[str, pd.Series], today: pd.Timestamp) -> dict:
    """today is in UTC. A day only counts once every market has closed."""
    last = (today - pd.Timedelta(hours=23)).tz_localize(None).normalize()
    rows, names = {}, {}
    for ticker in who:
        if ticker not in price:
            continue
        found = movers.scan(price[ticker][price[ticker].index <= last])
        if found:
            name, index = who[ticker]
            name = f"{name} ({ticker})" if name in names else name
            names[name] = ticker
            rows[ticker] = {"name": name, "index": index} | found
    rows = movers.fresh(rows)
    return {"date": max(r["day"] for r in rows.values()), "checked": len(who), "shares": rows}


def main():
    old = json.loads(STORE.read_text())["shares"] if STORE.exists() else {}
    who = companies(old)
    price = prices(list(who))
    if len(price) < ENOUGH * len(who) or not who:
        raise SystemExit(f"Only {len(price)} of {len(who)} loaded, so nothing was changed.")
    out = build(who, price, pd.Timestamp.now(tz="UTC"))
    text = json.dumps(out, separators=(",", ":"), ensure_ascii=False)
    STORE.write_text(text.replace('},"', '},\n"') + "\n")         # a line each, so GitHub only stores what changed
    print(f"{len(out['shares'])} of {len(who)} companies, to {out['date']}")


if __name__ == "__main__":
    main()
