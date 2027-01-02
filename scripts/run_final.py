"""Run the final test, 2015 to 2026, and store the answer for the app. Once.

    python scripts/run_final.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import limit, momentum, steady  # noqa: E402
from scripts.run_limit import short  # noqa: E402
from terminal import feeds  # noqa: E402


def main():
    where = feeds.DATA / "final_test.json"
    if where.exists():
        sys.exit("This has already been run. It only gets one go.")
    frame = pd.read_parquet(feeds.DATA / "final_prices.parquet")
    prices = {m: frame[m].dropna() for m in frame}
    saved = list(momentum.MARKETS)
    kinds = {k: [m for m in [*steady.KINDS.get(k, []), *limit.KINDS.get(k, []), *(saved if k == "Commodities" else [])] if m in prices] for k in ("Commodities", "Shares", "Bonds", "Currencies")}
    assert sorted(m for ms in kinds.values() for m in ms) == sorted(prices)
    fx = set(kinds["Currencies"])
    dear = lambda m: limit.DEAR["Currencies" if m in fx else "Other"]
    both = lambda some, **how: {"old": limit.summary(some, most=None, **how), "limit": limit.summary(some, **how)}
    pair = lambda some, **how: {k: short(r) for k, r in both(some, **how).items()}

    two, answer = both(prices), {}
    for name, most in (("old", None), ("limit", limit.MOST)):
        r, random = two[name], limit.random_ones(prices, most=most)
        answer[name] = short(r) | {"markets": r["markets"], "beats": float((random < r["sharpe"]).mean()), "luck": limit.luck(r["monthly"]), "fake": float(pd.Series(random).median()),
                                   "by_year": {str(y): float(x) for y, x in r["daily"].groupby(r["daily"].index.year).sum().items() if y >= 2015}}
    answer |= {"beats": answer["limit"]["beats"], "luck": answer["limit"]["luck"], "years": len(two["limit"]["monthly"]) / 12, "count": len(prices)}
    answer |= {"works": limit.works(answer), "better": limit.better(answer["old"], answer["limit"]) if answer["limit"]["cuts"] else None}
    answer["info"] = {"dear": pair(prices, hold=dear), "kinds": {k: pair({m: prices[m] for m in ms}) for k, ms in kinds.items()},
                      "saved": pair({m: prices[m] for m in saved if m in prices}), "without": {m: pair({k: p for k, p in prices.items() if k != m}) for m in prices}}
    where.write_text(json.dumps(answer, indent=1) + "\n")


if __name__ == "__main__":
    main()
