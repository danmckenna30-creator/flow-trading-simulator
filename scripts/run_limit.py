"""Run the test of the safety limit, and store the answer for the app.

    python scripts/run_limit.py

Uses stored prices that stop at the end of 2014. Only the 15 new markets count. The rest is for information.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import limit, momentum, steady  # noqa: E402
from terminal import feeds  # noqa: E402

KEPT = ("total", "sharpe", "fall", "trades", "cuts", "won", "buys", "sells")


def short(r: dict) -> dict:
    return {k: r[k] for k in KEPT}


def stretch(r: dict, keep) -> dict:
    """The same figures for some of the months."""
    m, d = r["monthly"][[bool(keep(x)) for x in r["monthly"].index]], r["daily"][[bool(keep(x)) for x in r["daily"].index]]
    return {"total": float(d.sum()), "sharpe": float(steady.sharpe(m.to_numpy())), "fall": limit.fall(d)}


def main():
    load = lambda name: {m: f[m].dropna() for f in [pd.read_parquet(feeds.DATA / name)] for m in f}
    stored = load("limit_prices.parquet")
    new = {m: stored[m] for kind in limit.KINDS.values() for m in kind}
    used = feeds.simple_prices() | load("steady_prices.parquet")
    assert set(new) == set(stored) and not set(new) & set(used) and all(p.index[-1] <= momentum.BUILD_END for p in (new | used).values())
    both = lambda prices, **how: {"old": limit.summary(prices, most=None, **how), "limit": limit.summary(prices, **how)}
    pair = lambda prices, **how: {k: short(r) for k, r in both(prices, **how).items()}

    main_two = both(new)
    random = limit.random_ones(new)
    answer = {k: short(r) | {"markets": r["markets"]} for k, r in main_two.items()} | {
        "beats": float((random < main_two["limit"]["sharpe"]).mean()), "fake": float(pd.Series(random).median()), "fake_high": float(pd.Series(random).quantile(.95)),
        "luck": limit.luck(main_two["limit"]["monthly"]), "years": len(main_two["limit"]["monthly"]) / 12}
    answer |= {"works": limit.works(answer), "better": limit.better(answer["old"], answer["limit"])}

    fx = {*limit.KINDS["Currencies"], *steady.KINDS["Currencies"]}
    dear = lambda m: limit.DEAR["Currencies" if m in fx else "Other"]
    every = new | used
    answer["info"] = {
        "dear": pair(new, hold=dear), "all": pair(every), "all_dear": pair(every, hold=dear),
        "limits": {str(x): short(limit.summary(new, most=x)) for x in (2.0, 4.0, 5.0)}, "all_limits": {str(x): short(limit.summary(every, most=x)) for x in (2.0, 4.0, 5.0)},
        "days": {str(k): short(limit.summary(new, early=k)) for k in (5, 10, 15)},
        "stretches": {name: {k: stretch(r, keep) for k, r in main_two.items()} for name, keep in
                      {"to 2007": lambda d: d.year <= 2007, "from 2008": lambda d: d.year >= 2008, "without 2008": lambda d: d.year != 2008}.items()},
        "without": {m: pair({k: p for k, p in new.items() if k != m}) for m in new},
        "kinds": {kind: pair({m: new[m] for m in ms}) for kind, ms in limit.KINDS.items()},
        "histories": limit.histories(new), "all_histories": limit.histories(every)}
    (feeds.DATA / "limit_test.json").write_text(json.dumps(answer, indent=1) + "\n")
    print(json.dumps(answer, indent=1))


if __name__ == "__main__":
    main()
