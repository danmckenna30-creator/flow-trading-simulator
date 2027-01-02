"""Get all 48 markets' daily closes for the final test and store them.

    python scripts/fetch_final_prices.py

2015 to 2026, and the year before so the rule can read its first signal. The rules are in NOTES.md, section 14.
"""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import limit, momentum, movers  # noqa: E402
from scripts import fetch_limit_prices as third  # noqa: E402
from scripts import fetch_steady_prices as second  # noqa: E402
from terminal import feeds  # noqa: E402

START = "2013-06-01"          # early enough to have 252 closes before 2015
NEW = [m for ms in limit.KINDS.values() for m in ms]
YAHOO = {m: t for m, (_, t) in momentum.MARKETS.items()} | second.YAHOO | {m: t for m, t in third.YAHOO.items() if m in NEW}


def download() -> dict[str, pd.Series]:
    out = {}
    for go in range(5):
        missing = {t: n for n, t in YAHOO.items() if n not in out}
        if not missing:
            break
        time.sleep(15 * go)
        prices = feeds.yahoo(list(missing), period="max").loc[START:str(limit.FINAL_END.date())]
        out |= {missing[t]: prices[t].dropna() for t in prices if prices[t].notna().any()}
    return out


def wrong(p: pd.Series) -> str:
    """Why a market can't be used, or nothing."""
    stuck = (p.diff() == 0).groupby((p.diff() != 0).cumsum()).sum().max()
    return ("a long gap" if p.index.to_series().diff().dt.days.max() > 30 else "stuck on one price" if stuck >= 10 else
            "stops before December 2026" if p.index[-1] < pd.Timestamp("2026-12-01") else "")


def main():
    raw = download()
    missing = [n for n in YAHOO if n not in raw]
    if missing:
        sys.exit(f"Nothing saved. Yahoo sent no prices for {', '.join(missing)}.")
    data = {n: movers.tidy(raw[n]) for n in YAHOO}
    fed = feeds.fred([*{s for _, a, _, b in second.BONDS.values() for s in (a, b)}, "DFF", *third.FED.values()], START).loc[START:str(limit.FINAL_END.date())]
    data |= {n: movers.tidy(second.bond(fed[a], years, fed[b], short, fed["DFF"].dropna())) for n, (years, a, short, b) in second.BONDS.items()}
    data |= {n: movers.tidy(1 / fed[s].dropna()) for n, s in third.FED.items()}
    data = {n: limit.final_years(p) for n, p in data.items()}
    for n, p in data.items():
        lost = len(raw[n].loc[p.index[0]:]) - len(p) if n in raw else 0
        print(f"{n:20}{p.index[0].date()} to {p.index[-1].date()}  {len(p)} closes, {lost} dropped as bad  {wrong(p)}")
    pd.DataFrame({n: p for n, p in data.items() if not wrong(p)}).sort_index().to_parquet(feeds.DATA / "final_prices.parquet")


if __name__ == "__main__":
    main()
