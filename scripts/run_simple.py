"""Run the simple momentum test and store the answer for the app, or pick the past signals for the game.

    python scripts/run_simple.py build
    python scripts/run_simple.py cases
    python scripts/run_simple.py steam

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
    out = []
    for market, price in prices().items():
        sides, s = simple.side(price).to_numpy(), simple.strength(price)
        first = int(np.argmax(s.notna().to_numpy()))
        for t in simple.trades(price, sides):
            if t["seen"] <= first:                 # already past the line on the first day, so nobody saw it cross
                continue
            start = max(t["seen"] - simple.BEFORE, 0)
            cut = slice(start, t["leave"] + 1)
            line = lambda x, digits: [None if np.isnan(v) else round(float(v), digits) for v in x[cut]]
            c = {"market": market, "day": str(price.index[t["seen"]].date()), "end": str(price.index[t["leave"]].date()), "cut": t["cut"], "side": t["side"],
                 "size": round(t["size"], 2), "price": line(price.to_numpy() / price.iloc[t["seen"]] * 100, 3),
                 "momentum": line(simple.momentum(price).to_numpy(), 1), "strength": line(s.to_numpy(), 3)}
            c |= {k: t[k] - start for k in ("seen", "enter", "leave")}
            c["rule"] = round(simple.yours(c, True, None), 2)
            out.append(c)
    out = [out[k] for k in np.random.default_rng(25).permutation(len(out))]          # a random order, the same every time
    (feeds.DATA / "simple_cases.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(len(out), "signals,", sum(c["rule"] > 0 for c in out), "made money, longest", max(c["leave"] - c["seen"] for c in out), "days, typical",
          np.median([c["leave"] - c["seen"] for c in out]))


def steam():
    path = feeds.DATA / "simple_test.json"
    store = json.loads(path.read_text()) | {"steam": simple.steam_test(feeds.simple_cases())}
    path.write_text(json.dumps(store, indent=1) + "\n")
    print(json.dumps(store["steam"], indent=1))


if __name__ == "__main__":
    {"build": test, "cases": cases, "steam": steam}[sys.argv[1]]()
