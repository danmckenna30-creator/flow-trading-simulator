"""Run the momentum test and store the answer for the app.

    python scripts/run_momentum.py build

Prices come from Yahoo and positions from the CFTC each time. Only the results are stored.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import momentum  # noqa: E402
from terminal import feeds  # noqa: E402


def table(until: pd.Timestamp) -> pd.DataFrame:
    """Every market's months, cut off at a date before anything is worked out."""
    prices, dates = feeds.yahoo([t for _, t in momentum.MARKETS.values()], "max"), feeds.news_dates()
    parts = []
    for market, (code, ticker) in momentum.MARKETS.items():
        price, held = prices[ticker].dropna().loc[:until], feeds.speculators(code).loc[:until]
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
