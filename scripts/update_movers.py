"""Run the simple momentum rule on every company in the S&P 500, S&P 400, FTSE 100 and FTSE 250. Runs each weekday night on GitHub.

    python scripts/update_movers.py

It also gets the analysts' profit forecasts, saves each new signal with its labels, and works out how the older ones have done.
About once a month it measures again how long companies take to price in news.
Saves data/movers.json, data/signals.json and data/speed.json. If too few prices load, the last one is kept, with its real date.
"""
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import analysts, movers, simple, speed  # noqa: E402
from terminal import feeds  # noqa: E402

STORE, LOG, SPEEDS = feeds.DATA / "movers.json", feeds.DATA / "signals.json", feeds.DATA / "speed.json"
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


def forecasts(tickers: list[str], old: dict, today: str) -> dict[str, dict]:
    """Each company's reading. If one doesn't load, its last one is used for up to a week."""
    def one(t):
        try:
            return t, analysts.read(*feeds.forecast(t)), True
        except KeyError:                                    # nobody forecasts this one
            return t, None, True
        except Exception:
            return t, None, False

    out = {}
    with ThreadPoolExecutor(4) as pool:
        for t, got, loaded in pool.map(one, tickers):
            before = (old.get(t) or {}).get("forecast")
            if got:
                out[t] = got | {"day": today}
            elif not loaded and before and (pd.Timestamp(today) - pd.Timestamp(before["day"])).days <= analysts.KEEP:
                out[t] = before
    return out


def lines(text: str) -> str:
    """A line each, so GitHub only stores what changed."""
    return text.replace('},"', '},\n"').replace("},{", "},\n{") + "\n"


def main():
    before = json.loads(STORE.read_text()) if STORE.exists() else {"date": "9999", "shares": {}}
    old, log = before["shares"], feeds.signal_log()
    who = companies(old)
    price = prices(list({**who, **{s["ticker"]: 0 for s in log if not all(k in s for k in analysts.AFTER)}}))        # still follow any that left an index
    loaded = sum(t in price for t in who)
    if loaded < ENOUGH * len(who) or not who:
        raise SystemExit(f"Only {loaded} of {len(who)} loaded, so nothing was changed.")
    now = pd.Timestamp.now(tz="UTC")
    out = build(who, price, now)
    rows = out["shares"]
    clean = {t: movers.tidy(p[p.index <= pd.Timestamp(out["date"])]) for t, p in price.items()}
    listed = {t: clean[t] for t in rows}
    for t, news in speed.latest(listed).items():
        rows[t]["news"] = news
    for t, f in forecasts(list(rows), old, str(now.date())).items():
        rows[t]["forecast"] = f
    calls = {t: movers.call(r, simple.LINE) for t, r in rows.items()}
    log = analysts.follow(log + analysts.new_signals(rows, calls, before["date"], out["date"], log), clean)
    dump = lambda x: lines(json.dumps(x, separators=(",", ":"), ensure_ascii=False))
    STORE.write_text(dump(out))
    LOG.write_text(dump(log))
    when = feeds.speeds()["date"]
    if when is None or (now.tz_localize(None) - pd.Timestamp(when)).days >= speed.STALE:
        SPEEDS.write_text(dump(speed.measure(listed, {t: (r.get("forecast") or {}).get("people") for t, r in rows.items()}, out["date"])))
    print(f"{len(rows)} of {len(who)} companies, to {out['date']}. {sum('forecast' in r for r in rows.values())} have forecasts. {len(log)} signals saved so far.")


if __name__ == "__main__":
    main()
