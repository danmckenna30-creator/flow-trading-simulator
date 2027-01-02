"""Get the 20 markets' daily prices for the steady risk test and store them.

    python scripts/fetch_steady_prices.py

January 2000 to the end of 2014 only. Anything later is cut off as soon as it arrives, so the final test years stay unseen.
Currencies and shares are Yahoo's closes. Bonds are worked out from the Fed's yields, because Yahoo's bond futures drop every
time one contract replaces the next. The reasons are in NOTES.md, section 12.
"""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import gilts, movers  # noqa: E402
from terminal import feeds  # noqa: E402

START, END = "2000-01-01", "2014-12-31"
YAHOO = {"Euro": "6E=F", "Pound": "6B=F", "Yen": "6J=F", "Australian dollar": "6A=F", "Canadian dollar": "6C=F", "Swiss franc": "6S=F", "New Zealand dollar": "6N=F",
         "Mexican peso": "6M=F", "S&P 500": "ES=F", "Nasdaq 100": "NQ=F", "Nikkei 225": "^N225", "FTSE 100": "^FTSE", "DAX": "^GDAXI", "CAC 40": "^FCHI", "Hang Seng": "^HSI",
         "Russell 2000": "^RUT"}
FROM = dict.fromkeys(list(YAHOO)[:7], "2002-01-01") | {"Mexican peso": "2002-11-01"}        # before these there was about a close a week, or a contract far from today's price
BONDS = {"US 2-year": (2, "DGS2", 1, "DGS1"), "US 5-year": (5, "DGS5", 3, "DGS3"), "US 10-year": (10, "DGS10", 7, "DGS7"), "US 20-year": (20, "DGS20", 10, "DGS10")}
TRIES, WAIT = 5, 20          # Yahoo turns requests away when it gets too many, so wait and ask again


def download() -> dict[str, pd.Series]:
    """Each market's closes as Yahoo has them, cut to the test's years."""
    out = {}
    for go in range(TRIES):
        missing = {t: n for n, t in YAHOO.items() if n not in out}
        if not missing:
            break
        time.sleep(WAIT * go)
        prices = feeds.yahoo(list(missing), period="max").loc[START:END]
        out |= {missing[t]: prices[t].dropna() for t in prices if prices[t].notna().any()}
    return out


def bond(y: pd.Series, years: int, shorter: pd.Series, short_years: int, overnight: pd.Series) -> pd.Series:
    """What 100 put into one bond would grow to with borrowed money: the price change and the interest, less the cost of borrowing.

    Each day it's a new bond at that day's yield, a day older by the next close. gilts.daily_profit does the same for 10-year gilts.
    """
    t = pd.DataFrame({"y": y, "short": shorter}).dropna()
    before, days = t["y"].shift(1), t.index.to_series().diff().dt.days
    price = gilts.bond_price(t["y"], before, years) - 100
    slope = ((t["y"] - t["short"]) / (years - short_years)).shift(1)
    a_point = gilts.bond_price(before - .5, before, years) - gilts.bond_price(before + .5, before, years)
    cost = overnight.reindex(overnight.index.union(t.index)).ffill().reindex(t.index).shift(1)
    made = price + (before + slope * a_point - cost) * days / 365
    return 100 * (1 + made.fillna(0) / 100).cumprod()


def main():
    raw = download()
    missing = [n for n in YAHOO if n not in raw]
    if missing:
        sys.exit(f"Nothing saved. Yahoo sent no prices for {', '.join(missing)}.")
    data = {n: movers.tidy(raw[n]).loc[FROM.get(n, START):] for n in YAHOO}
    fed = feeds.fred([*{s for _, a, _, b in BONDS.values() for s in (a, b)}, "DFF"], START).loc[START:END]
    data |= {n: movers.tidy(bond(fed[a], years, fed[b], short, fed["DFF"].dropna())) for n, (years, a, short, b) in BONDS.items()}
    frame = pd.DataFrame(data).sort_index()
    assert frame.index[0] >= pd.Timestamp(START) and frame.index[-1] <= pd.Timestamp(END)
    frame.to_parquet(feeds.DATA / "steady_prices.parquet")
    for n in frame:
        print(f"{n:20}{frame[n].first_valid_index().date()} to {frame[n].last_valid_index().date()}  {frame[n].count()} closes")


if __name__ == "__main__":
    main()
