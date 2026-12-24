"""Refresh what big money managers held each week, and what each type of trend fund should have held.

    python scripts/update_positions.py

Positions are from the CFTC, published every Friday for the Tuesday before. Prices are
front-month futures from Yahoo. Only the direction of each signal is stored, not the prices.
"""
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import fund_match  # noqa: E402
from terminal import feeds  # noqa: E402

CFTC = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
MARKETS = {"Gold": ("088691", "GC=F"), "Silver": ("084691", "SI=F"), "Copper": ("085692", "HG=F"), "WTI crude": ("067651", "CL=F"),
           "Natural gas": ("023651", "NG=F"), "Corn": ("002602", "ZC=F"), "Wheat": ("001602", "ZW=F")}
FRESH = {"Sugar": ("080732", "SB=F"), "Coffee": ("083731", "KC=F"), "Cotton": ("033661", "CT=F"),
         "Soybeans": ("005602", "ZS=F"), "Platinum": ("076651", "PL=F"), "Live cattle": ("057642", "LE=F")}
FIELDS = ["m_money_positions_long_all", "m_money_positions_short_all", "open_interest_all"]


def positions(code: str) -> pd.Series:
    r = requests.get(CFTC, timeout=60, params={
        "$select": ",".join(["report_date_as_yyyy_mm_dd", *FIELDS]), "$where": f"cftc_contract_market_code='{code}'",
        "$order": "report_date_as_yyyy_mm_dd", "$limit": 5000})
    r.raise_for_status()
    t = pd.DataFrame(r.json())
    t.index = pd.to_datetime(t.pop("report_date_as_yyyy_mm_dd"))
    t = t.astype(float)
    return ((t[FIELDS[0]] - t[FIELDS[1]]) / t[FIELDS[2]]).rename("held")


def main():
    prices = feeds.yahoo([t for _, t in MARKETS.values()], "max")
    parts = []
    for market, (code, ticker) in MARKETS.items():
        side = fund_match.sides(prices[ticker])
        week = positions(code)
        part = side.reindex(week.index, method="ffill", tolerance=pd.Timedelta(days=4)).join(week).dropna()
        parts.append(part.assign(market=market))
        print(f"{market}: {len(part)} weeks, {part.index[0].date()} to {part.index[-1].date()}")
    table = pd.concat(parts).round({"held": 4})
    table[fund_match.LOOKBACKS] = table[fund_match.LOOKBACKS].astype(int)
    table[["market", "held", *fund_match.LOOKBACKS]].to_csv(feeds.DATA / "fund_positions.csv", index_label="date")


if __name__ == "__main__":
    main()
