"""Run the simple momentum test and store the answer for the app, or pick the past signals for the game.

    python scripts/run_simple.py build
    python scripts/run_simple.py cases
    python scripts/run_simple.py steam
    python scripts/run_simple.py sliders

Prices come from Yahoo each time and are cut off at the end of 2014 before anything is worked out.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import momentum, simple  # noqa: E402
from terminal import feeds  # noqa: E402


def prices() -> dict[str, pd.Series]:
    frame = feeds.yahoo([t for _, t in momentum.MARKETS.values()], "max").loc[:momentum.BUILD_END]
    return {m: frame[t].where(lambda x: x > 0).dropna() for m, (_, t) in momentum.MARKETS.items()}


def test():
    data = prices()
    result = {"build": simple.run(data)}
    result["build"]["others"] = [{"lookback": k, "line": x, **{f: v for f, v in simple.run(data, k, x, sets=0).items() if f in ("trades", "won", "total", "ratio")}}
                                 for k in simple.TRY_LOOKBACKS for x in simple.TRY_LINES]
    (feeds.DATA / "simple_test.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1), simple.passed(result["build"]))


def cases():
    data = prices()
    pd.DataFrame(data).to_parquet(feeds.DATA / "simple_prices.parquet")              # for changing the settings in the game
    out = simple.signals(data)
    (feeds.DATA / "simple_cases.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(len(out), "signals,", sum(c["rule"] > 0 for c in out), "made money, longest", max(c["leave"] - c["seen"] for c in out), "days, typical",
          np.median([c["leave"] - c["seen"] for c in out]))


def steam():
    path = feeds.DATA / "simple_test.json"
    store = json.loads(path.read_text()) | {"steam": simple.steam_test(feeds.simple_cases())}
    path.write_text(json.dumps(store, indent=1) + "\n")
    print(json.dumps(store["steam"], indent=1))


def sliders():
    """How many random versions the rule beats at every position of the slider, and the chance of no real profit, so the page doesn't have to work them out."""
    data = feeds.simple_prices()
    path = feeds.DATA / "simple_test.json"
    found = {str(x): simple.run(data, line=x) for x in simple.LINES}
    store = json.loads(path.read_text()) | {"beats": {x: r["beats"] for x, r in found.items()}, "chance": {x: r["chance_of_nothing"] for x, r in found.items()}}
    path.write_text(json.dumps(store, indent=1) + "\n")
    print(len(store["beats"]), "positions stored")


if __name__ == "__main__":
    {"build": test, "cases": cases, "steam": steam, "sliders": sliders}[sys.argv[1]]()
