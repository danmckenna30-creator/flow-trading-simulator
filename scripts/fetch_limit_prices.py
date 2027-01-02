"""Get the 15 markets' daily closes for the safety limit test and store them.

    python scripts/fetch_limit_prices.py

January 2000 to the end of 2014 only. Anything later is cut off as soon as it arrives, so the final test years stay unseen.
It asks for 20 and leaves out any with bad prices. NOTES.md, section 13, says how that's decided.
"""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import movers  # noqa: E402
from terminal import feeds  # noqa: E402

START, END = "2000-01-01", "2014-12-31"
YAHOO = {"Heating oil": "HO=F", "Petrol": "RB=F", "Palladium": "PA=F", "Soybean oil": "ZL=F", "Soybean meal": "ZM=F", "Lean hogs": "HE=F", "Feeder cattle": "GF=F", "Kansas wheat": "KE=F", "Oats": "ZO=F",
         "Spain": "^IBEX", "Switzerland": "^SSMI", "Canada": "^GSPTSE", "Australia": "^AXJO", "Korea": "^KS11", "Netherlands": "^AEX", "Sweden": "^OMX", "Singapore": "^STI", "Taiwan": "^TWII"}
FED = {"Swedish krona": "DEXSDUS", "Norwegian krone": "DEXNOUS"}              # kronor for a dollar, so it's turned over to be the dollar price of one
ENOUGH, TRIES, WAIT = 1000, 5, 15


def download() -> dict[str, pd.Series]:
    out = {}
    for go in range(TRIES):
        missing = {t: n for n, t in YAHOO.items() if n not in out}
        if not missing:
            break
        time.sleep(WAIT * go)
        prices = feeds.yahoo(list(missing), period="max").loc[START:END]
        out |= {missing[t]: prices[t].dropna() for t in prices if prices[t].notna().any()}
    fed = feeds.fred(list(FED.values()), START).loc[START:END]
    return out | {n: 1 / fed[s].dropna() for n, s in FED.items()}


def bad(p: pd.Series) -> bool:
    """Too many huge jumps, a long gap, or stuck on one price."""
    stuck = (p.diff() == 0).groupby((p.diff() != 0).cumsum()).sum().max()
    return bool((p.pct_change().abs() > .12).sum() > 5 or p.index.to_series().diff().dt.days.max() > 30 or stuck >= 10)


def main():
    raw = download()
    data = {n: movers.tidy(raw[n]) for n in [*YAHOO, *FED] if n in raw}
    short = [n for n in [*YAHOO, *FED] if n not in data or len(data[n]) < ENOUGH or bad(data[n])]
    frame = pd.DataFrame({n: p for n, p in data.items() if n not in short}).sort_index()
    assert frame.index[0] >= pd.Timestamp(START) and frame.index[-1] <= pd.Timestamp(END)
    frame.to_parquet(feeds.DATA / "limit_prices.parquet")
    for n in frame:
        print(f"{n:16}{frame[n].first_valid_index().date()} to {frame[n].last_valid_index().date()}  {frame[n].count()} closes, {len(raw[n]) - frame[n].count()} dropped as bad")
    if short:
        print("Left out for too few closes or bad prices:", ", ".join(short))


if __name__ == "__main__":
    main()
