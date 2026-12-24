"""Run the momentum test and store the answer for the app.

    python scripts/run_momentum.py build

Prices come from Yahoo and positions from the CFTC each time. Only the results are stored.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import momentum  # noqa: E402
from scripts.update_positions import FRESH, MARKETS  # noqa: E402
from terminal import feeds  # noqa: E402

OLDER = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
EVERY = {**MARKETS, **FRESH}


def speculators(code: str) -> pd.Series:
    """Net position of the CFTC's non-commercial group, as a share of all open contracts, each week."""
    long, short, every = "noncomm_positions_long_all", "noncomm_positions_short_all", "open_interest_all"
    r = requests.get(OLDER, timeout=60, params={
        "$select": f"report_date_as_yyyy_mm_dd,{long},{short},{every}", "$where": f"cftc_contract_market_code='{code}'",
        "$order": "report_date_as_yyyy_mm_dd", "$limit": 5000})
    r.raise_for_status()
    t = pd.DataFrame(r.json())
    t.index = pd.to_datetime(t.pop("report_date_as_yyyy_mm_dd"))
    t = t.astype(float)
    held = (t[long] - t[short]) / t[every]
    return held[~held.index.duplicated()].rename("held")


def table(until: pd.Timestamp) -> pd.DataFrame:
    """Every market's months, cut off at a date before anything is worked out."""
    prices, dates = feeds.yahoo([t for _, t in EVERY.values()], "max"), feeds.news_dates()
    parts = []
    for market, (code, ticker) in EVERY.items():
        price, held = prices[ticker].dropna().loc[:until], speculators(code).loc[:until]
        parts.append(momentum.months(price, held, market, dates))
    return pd.concat(parts).sort_index()


def main(name: str):
    ends = {"build": momentum.BUILD_END, "mock": momentum.MOCK_END}
    result = momentum.run(table(ends[name]), name)
    path = feeds.DATA / "momentum_test.json"
    store = json.loads(path.read_text()) if path.exists() else {}
    store[name] = result
    path.write_text(json.dumps(store, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
