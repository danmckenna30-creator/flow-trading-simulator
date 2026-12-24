"""Refresh the list of US Treasury auctions stored in data/.

    python scripts/update_auctions.py

From the US Treasury's own records. Ordinary notes and bonds only, so nothing linked to inflation
and nothing with a floating rate.
"""
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal import feeds  # noqa: E402

URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query"
FIELDS = {"auction_date": "date", "original_security_term": "term", "reopening": "top_up", "offering_amt": "dollars"}
TERMS = {"2-Year": "2Y", "5-Year": "5Y", "10-Year": "10Y", "30-Year": "30Y"}


def main():
    r = requests.get(URL, timeout=60, params={
        "fields": ",".join([*FIELDS, "inflation_index_security", "floating_rate"]),
        "filter": "auction_date:gte:2005-01-01,security_type:in:(Note,Bond)", "page[size]": 10000, "sort": "auction_date"})
    r.raise_for_status()
    raw = pd.DataFrame(r.json()["data"])
    plain = raw[(raw["inflation_index_security"] != "Yes") & (raw["floating_rate"] != "Yes") & raw["original_security_term"].isin(TERMS)]
    table = plain[list(FIELDS)].rename(columns=FIELDS)
    table["term"] = table["term"].map(TERMS)
    table = table[pd.to_datetime(table["date"]) <= pd.Timestamp.today()]
    table.to_csv(feeds.DATA / "us_auctions.csv", index=False)
    print(table.groupby("term").size().to_dict(), table["date"].min(), table["date"].max())


if __name__ == "__main__":
    main()
