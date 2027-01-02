"""Run the test of steady risk and the new exit, and store the answer for the app.

    python scripts/run_steady.py

Uses stored prices that stop at the end of 2014. Only the 20 new markets count. The rest is for information.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import momentum, steady  # noqa: E402
from terminal import feeds  # noqa: E402


def main():
    frame = pd.read_parquet(feeds.DATA / "steady_prices.parquet")
    new, old = {m: frame[m].dropna() for m in frame}, feeds.simple_prices()
    assert sorted(new) == sorted(m for kind in steady.KINDS.values() for m in kind) and set(old) == set(momentum.MARKETS)
    assert all(p.index[-1] <= momentum.BUILD_END and p.index.is_monotonic_increasing and p.index.is_unique and (p > 0).all() for p in (new | old).values())
    new = {m: new[m] for kind in steady.KINDS.values() for m in kind}           # always the same order, so the random versions are too
    build = steady.run(new)
    groups = {kind: {m: new[m] for m in markets} for kind, markets in steady.KINDS.items()} | {"Commodities": old, "All 33": new | old}
    others = {}
    for name, prices in groups.items():
        r = steady.run(prices, sets=0)
        others[name] = {k: r[k] for k in ("versions", "changes", "years", "to")}
    answer = {"build": build, "passed": steady.passed(build), "others": others}
    (feeds.DATA / "steady_test.json").write_text(json.dumps(answer, indent=1) + "\n")
    print(json.dumps(answer, indent=1))


if __name__ == "__main__":
    main()
