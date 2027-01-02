"""Run the test of getting in earlier on the practice years, and store the answer for the app.

    python scripts/run_early.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import early, limit, momentum, steady  # noqa: E402
from terminal import feeds  # noqa: E402


def prices() -> dict[str, pd.Series]:
    """All 48 markets, 2000 to 2026."""
    load = lambda name: {m: f[m].dropna() for f in [pd.read_parquet(feeds.DATA / name)] for m in f}
    first, last = feeds.simple_prices() | load("steady_prices.parquet") | load("limit_prices.parquet"), load("final_prices.parquet")
    assert set(first) == set(last)
    return {m: early.joined(first[m], last[m]) for m in last}


def main():
    data = prices()
    answer, months = early.run(data), limit.months(data)
    fx = {*limit.KINDS["Currencies"], *steady.KINDS["Currencies"]}
    kind = {m: k for k in ("Shares", "Bonds", "Currencies") for m in [*steady.KINDS.get(k, []), *limit.KINDS.get(k, [])]}
    by_market = early.every(data, months)
    total = lambda x: {v: early.halves(f.sum(axis=1)) for v, f in x.items()}
    for v, rule in early.VERSIONS.items():
        t = [x for p in data.values() for x in limit.trades(p, early.side(p, *rule))]
        answer["versions"][v] |= {"trades": len(t), "won": sum(x["made"] > 0 for x in t) / len(t), "average": sum(x["made"] for x in t) / len(t), "cuts": sum(len(x["cut"]) for x in t)}
    dear = {v: pd.DataFrame({m: early.by_month(p, early.side(p, *rule)[None], months, hold=limit.DEAR["Currencies" if m in fx else "Other"])[0] for m, p in data.items()}, months)
            for v, rule in early.VERSIONS.items()}
    then = max(early.VERSIONS, key=lambda v: answer["versions"][v]["before"]["sharpe"])
    answer["info"] = {"picked_in_2014": then, "dear": total(dear), "costs": {str(c): total(early.every(data, months, cost=c)) for c in (0.0, .0002, .001)},
                      "kinds": {k: {v: early.halves(f[[m for m in f if kind.get(m, "Commodities") == k]].sum(axis=1)) for v, f in by_market.items()} for k in ("Commodities", "Shares", "Bonds", "Currencies")},
                      "years": {v: {str(y): float(x) for y, x in f.sum(axis=1).groupby(f.index.year).sum().items()} for v, f in by_market.items()}}
    assert len(momentum.MARKETS) == sum(m not in kind for m in data) - len(limit.KINDS["Commodities"])
    (feeds.DATA / "early_test.json").write_text(json.dumps(answer, indent=1) + "\n")


if __name__ == "__main__":
    main()
