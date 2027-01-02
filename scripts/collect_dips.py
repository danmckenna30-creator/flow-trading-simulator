"""Collect company prices and filings for the dips test. About 10 minutes the first time. It carries on where it left off.

    python scripts/collect_dips.py ~/dips_data first
    python scripts/collect_dips.py ~/dips_data locked

The locked years are only for once the first years have passed. None of the raw data is kept in the repo.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import crowd, dips, movers  # noqa: E402
from scripts import collect_crowd as reader  # noqa: E402
from terminal import feeds  # noqa: E402

ENDS = {"first": dips.FIRST_END, "locked": dips.LOCKED_END}


def prices(tickers: list[str], end: pd.Timestamp) -> dict[str, pd.DataFrame]:
    """Opens and closes, put right for splits and dividends, and cut off at the end of the years being tested."""
    import yfinance as yf
    parts, got = [], set()
    for attempt in range(3):
        left = [t for t in tickers if t not in got]
        for i in range(0, len(left), 60):
            p = yf.download(left[i:i + 60], start="2009-01-01", end=str((end + pd.Timedelta(days=1)).date()), auto_adjust=True, progress=False)[["Open", "Close"]]
            p = p.loc[:, p.notna().any()]
            got |= set(p["Close"].columns) if "Close" in p else set()
            parts.append(p)
            time.sleep(1)
        time.sleep(5)
    both = pd.concat(parts, axis=1)
    both.index = pd.to_datetime(both.index).tz_localize(None)
    return {k: both[k].loc[:, ~both[k].columns.duplicated()].loc[:end].astype(float) for k in ("Open", "Close")}


def join(lists: pd.DataFrame, companies: dict, raw: dict[str, pd.DataFrame]) -> dict:
    """Every table has days down and companies across."""
    close = raw["Close"].where(lambda x: x > 0)
    days = close.index[close.notna().sum(axis=1) > 200]
    lists = lists[[bool((companies.get(n) or {}).get("days")) for n in lists["cik"]]]
    lists = lists[lists["now"].isin(close.columns[close.notna().any()])]
    keys = sorted(lists["now"].unique())
    close = pd.DataFrame({k: movers.tidy(close[k].dropna()) for k in keys}).reindex(days)
    allowed, size = pd.DataFrame(False, days, keys), pd.DataFrame("", days, keys)
    for year, group in lists.groupby("year"):                    # each July's list lasts until the next one
        span = (days >= f"{year}-07-01") & (days < f"{year + 1}-07-01")
        for now, kind in zip(group["now"], group["size"]):
            allowed.loc[span, now], size.loc[span, now] = True, kind
    number, sector = lists.groupby("now")["cik"].last(), lists.sort_values("year", kind="stable").groupby("now")["sector"].last()
    filed = pd.DataFrame({k: crowd.filing_days(days, companies[number[k]]["days"]) for k in keys}, days)
    return {"open": dips.clean_open(raw["Open"].reindex(index=days, columns=keys), close), "close": close, "filed": filed, "allowed": allowed & close.notna(), "size": size,
            "sector": sector.reindex(keys).replace("Telecommunication", "Communication Services")}


def main(folder: Path, years: str):
    end = ENDS[years]
    lists = pd.read_csv(feeds.DATA / "share_lists.csv").dropna(subset=["cik"])
    lists = lists[lists["year"] <= end.year].assign(cik=lambda x: x["cik"].astype(int))
    reader.filings(folder / "filings", sorted(lists["cik"].unique()))
    companies = {int(p.stem): json.loads(p.read_text()) for p in (folder / "filings").glob("*.json")}
    lists["now"] = [reader.ticker_now(t, companies.get(n)) for t, n in zip(lists["ticker"], lists["cik"])]
    tables = join(lists, companies, prices(sorted(lists["now"].dropna().unique()), end))
    pd.to_pickle(tables, folder / f"{years}.pkl")
    have = {y: np.mean([t in tables["close"] and tables["close"][t][f"{y}-07"].notna().any() if isinstance(t, str) else False for t in g["now"]]) for y, g in lists.groupby("year")}
    print(tables["close"].shape, tables["close"].index[0].date(), tables["close"].index[-1].date(), "share of each list with prices:", {y: round(float(x), 2) for y, x in have.items()})


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), sys.argv[2])
