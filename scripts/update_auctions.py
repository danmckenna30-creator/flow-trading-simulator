"""Refresh the lists of past and coming US Treasury auctions stored in data/.

    python scripts/update_auctions.py

From the US Treasury's own records. Ordinary notes and bonds only, so nothing linked to inflation
and nothing with a floating rate.
"""
import re
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal import feeds  # noqa: E402

URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query"
FIELDS = {"auction_date": "date", "security_term": "term", "reopening": "top_up", "offering_amt": "dollars"}
TERMS = {2: "2Y", 5: "5Y", 10: "10Y", 30: "30Y"}
SMALLEST = 1e9       # leaves out the Treasury's tiny test auctions


def term(text: str) -> str | None:
    """The kind of bond, from how long it has left: "9-Year 10-Month" is a 10-year.

    What it was first sold as can mislead. In November 2019 an old 10-year was topped up as a new 3-year.
    """
    years, months = (re.search(rf"(\d+)-{unit}", text) for unit in ("Year", "Month"))
    left = (int(years[1]) if years else 0) + (int(months[1]) if months else 0) / 12
    return next((name for size, name in TERMS.items() if abs(left - size) <= 0.3), None)


def main():
    r = requests.get(URL, timeout=60, params={
        "fields": ",".join([*FIELDS, "inflation_index_security", "floating_rate"]),
        "filter": "auction_date:gte:1979-01-01,security_type:in:(Note,Bond)", "page[size]": 10000, "sort": "auction_date"})
    r.raise_for_status()
    raw = pd.DataFrame(r.json()["data"])
    plain = raw[(raw["inflation_index_security"] != "Yes") & (raw["floating_rate"] != "Yes")]
    table = plain[list(FIELDS)].rename(columns=FIELDS)
    table["term"] = table["term"].map(term)
    held = (pd.to_datetime(table["date"]) <= pd.Timestamp.today()) & (table["dollars"].astype(float) >= SMALLEST)
    table = table[held].dropna(subset=["term"])
    table.to_csv(feeds.DATA / "us_auctions.csv", index=False)
    print(table.groupby("term").size().to_dict(), table["date"].min(), table["date"].max())

    coming = pd.concat([feeds.auction_calendar(term).assign(term=term) for term in TERMS.values()])
    if coming.empty:
        raise SystemExit("No calendar came back, so the stored one was left alone.")
    coming.sort_values(["date", "term"]).to_csv(feeds.DATA / "us_auction_calendar.csv", index=False)
    print("Coming up:", coming.groupby("term")["date"].agg(["min", "max", "size"]).to_string())


if __name__ == "__main__":
    main()
