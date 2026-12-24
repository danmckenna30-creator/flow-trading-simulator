"""Run the levels test on the seven commodities and store the answer for the app.

    python scripts/run_levels.py build

Prices come from Yahoo each time and are not stored. Only the results are.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import fund_match, level_test  # noqa: E402
from scripts.update_positions import FRESH, MARKETS  # noqa: E402
from terminal import feeds  # noqa: E402


def main(name: str):
    markets = FRESH if name == "fresh" else MARKETS
    raw = feeds.yahoo([t for _, t in markets.values()], "max")
    prices = {m: raw[t].dropna() for m, (_, t) in markets.items()}
    table = feeds.fund_positions()
    mix = fund_match.find_mix(table[table["date"] <= fund_match.FIT_END])
    result = level_test.run(prices, mix, name)
    result["from"] = str(min(level_test.stretch(p, name).index[0] for p in prices.values()).date())
    result["to"] = str(max(level_test.stretch(p, name).index[-1] for p in prices.values()).date())
    path = feeds.DATA / "levels_test.json"
    store = json.loads(path.read_text()) if path.exists() else {}
    store[name] = result
    path.write_text(json.dumps(store, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
