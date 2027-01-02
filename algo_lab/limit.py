"""The momentum rule with a safety limit: leave a trade alone unless it gets really big, and then cap it.

The rules are in NOTES.md, section 13, and were written before any of this was run. Signals, first sizes and dealing costs are simple.py's.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import simple, steady

MOST = 3.0             # times the risk a trade starts with
CHEAP = 0.002          # a year, to hold a dated bet or a future
DEAR = {"Currencies": 0.015, "Other": 0.034}        # a year on top of interest, to hold IG's daily spread bets in January 2027
KINDS = {"Commodities": ["Heating oil", "Soybean oil", "Feeder cattle", "Kansas wheat"],
         "Shares": ["Spain", "Switzerland", "Canada", "Australia", "Korea", "Netherlands", "Sweden", "Singapore", "Taiwan"],
         "Currencies": ["Swedish krona", "Norwegian krone"]}


def checks(days: pd.DatetimeIndex, early: int = 0) -> np.ndarray:
    """The closes the limit is looked at on: each month's last, or some trading days before it."""
    ends = steady.month_ends(days) - early
    return ends[ends >= 0]


def trades(price: pd.Series, sides, most: float | None = MOST, hold: float = CHEAP, early: int = 0) -> list[dict]:
    """simple.trades with the limit and a yearly cost of holding. most is None for the old rule. cut is the closes where the size was cut."""
    p, usual, found = price.to_numpy(), simple.normal_month(price), simple.trades(price, np.asarray(sides))
    gone = np.diff(price.index.to_numpy()) / np.timedelta64(365, "D")
    look = checks(price.index, early) if most else []
    for t in found:
        a, b = t["enter"], t["leave"]
        units, t["cut"] = np.full(b - a + 1, t["size"] / p[a]), []
        units[-1] = 0.0
        for m in look:
            if a <= m < b - 1 and units[m - a] * p[m] * usual[m] > most * simple.WORTH:
                units[m + 1 - a:-1] = most * simple.WORTH / usual[m] / p[m + 1]
                t["cut"].append(int(m + 1))
        t["pounds"] = steady.pounds(p[a:b + 1], t["side"] * units)
        t["pounds"][1:] -= hold * units[:-1] * p[a:b] * gone[a:b]
        t["made"] = float(t["pounds"].sum())
    return found


def daily(price: pd.Series, sides, **how) -> pd.Series:
    return steady.add_up(price, trades(price, sides, **how))


def months(prices: dict[str, pd.Series]) -> pd.PeriodIndex:
    """From the first month any market could give a signal."""
    return pd.period_range(min(simple.strength(p).first_valid_index() for p in prices.values()), max(p.index[-1] for p in prices.values()), freq="M")


def together(pounds: list[pd.Series]) -> pd.Series:
    return pd.concat(pounds, axis=1).fillna(0).sum(axis=1).sort_index()


def fall(pounds) -> float:
    """The worst drop from a high, counting the start as one."""
    total = np.cumsum(np.asarray(pounds, float))
    return float((total - np.maximum(np.maximum.accumulate(total), 0)).min())


def summary(prices: dict[str, pd.Series], hold=CHEAP, **how) -> dict:
    """One version on a set of markets. hold can be one cost, or a function of the market's name."""
    found = {m: trades(p, simple.side(p), hold=hold(m) if callable(hold) else hold, **how) for m, p in prices.items()}
    total = together([steady.add_up(prices[m], t) for m, t in found.items()])
    monthly = total.groupby(total.index.to_period("M")).sum().reindex(months(prices), fill_value=0.0)
    every = [t for x in found.values() for t in x]
    return {"total": float(total.sum()), "sharpe": float(steady.sharpe(monthly.to_numpy())), "fall": fall(total), "trades": len(every), "cuts": sum(len(t["cut"]) for t in every),
            "won": float(np.mean([t["made"] > 0 for t in every])), "buys": float(sum(t["made"] for t in every if t["side"] > 0)), "sells": float(sum(t["made"] for t in every if t["side"] < 0)),
            "markets": {m: float(sum(t["made"] for t in x)) for m, x in found.items()}, "monthly": monthly, "daily": total}


def luck(monthly: pd.Series, draws: int = 10_000, seed: int = 1) -> float:
    """The chance of doing this well if there were really nothing there."""
    q = monthly.groupby(monthly.index.asfreq("Q")).sum().to_numpy()
    pick = np.random.default_rng(seed).integers(len(q), size=(draws, len(q)))
    return float((steady.ratio((q - q.mean())[pick]) >= steady.ratio(q)).mean())


def random_ones(prices: dict[str, pd.Series], sets: int = 2000, seed: int = 1, **how) -> np.ndarray:
    """The Sharpe ratio of the same trades at the wrong times."""
    rng, when = np.random.default_rng(seed), months(prices)
    total = np.zeros((sets, len(when)))
    for p in prices.values():
        sides = simple.side(p).to_numpy()
        if not sides.any():
            continue
        first = int(np.argmax(sides != 0))
        shifts, which = np.unique(simple.fair_shifts(len(p) - first, rng, sets), return_inverse=True)
        made = np.array([x.groupby(x.index.to_period("M")).sum().reindex(when, fill_value=0.0).to_numpy() for x in (daily(p, steady.moved(sides, first, [s])[0], **how) for s in shifts)])
        total += made[which]
    return steady.sharpe(total)


def histories(prices: dict[str, pd.Series], runs: int = 2000, seed: int = 1, **how) -> dict:
    """Made-up histories from whole quarters and random markets, the same ones for both rules. Says how often the limit comes out ahead."""
    when = months(prices)
    quarter = when.asfreq("Q")
    both = [np.array([d.groupby(d.index.to_period("M")).sum().reindex(when, fill_value=0.0).to_numpy() for d in (daily(p, simple.side(p), most=m, **how) for p in prices.values())]) for m in (None, MOST)]
    blocks, rng, out = [np.flatnonzero(quarter == q) for q in quarter.unique()], np.random.default_rng(seed), []
    for _ in range(runs):
        days = np.concatenate([blocks[k] for k in rng.integers(len(blocks), size=len(blocks))])
        who = rng.integers(len(prices), size=len(prices))
        old, new = (x[who][:, days].sum(axis=0) for x in both)
        out.append((fall(new) > fall(old), steady.sharpe(new) > steady.sharpe(old), new.sum() / old.sum() if old.sum() > 0 else np.nan, fall(new) / fall(old) if fall(old) < 0 else np.nan))
    x = np.array(out, float)
    return {"smaller_fall": float(x[:, 0].mean()), "better_sharpe": float(x[:, 1].mean()), "kept": float(np.nanmedian(x[:, 2])), "fall_ratio": float(np.nanmedian(x[:, 3]))}


def works(result: dict) -> bool:
    return bool(result["limit"]["total"] > 0 and result["beats"] >= .95 and result["luck"] < .05)


def better(old: dict, new: dict) -> bool:
    return bool(new["fall"] >= .9 * old["fall"] and new["total"] >= .9 * old["total"] and new["sharpe"] >= old["sharpe"])


def on_a_pot(pounds: float, years: float = 1.0, pot: float = 10_000) -> float:
    """What a total would have been, a year, on a pot this size, at the trading account's normal size of 0.25% a trade."""
    return pounds * pot * .0025 / simple.WORTH / years


FINAL_START, FINAL_END = pd.Timestamp("2015-01-01"), pd.Timestamp("2026-12-31")


def final_years(price: pd.Series) -> pd.Series:
    """Just enough closes before 2015 for the rule to read its first signal on the first close of 2015."""
    return price.iloc[max(price.index.searchsorted(FINAL_START) - simple.LOOKBACK, 0):].loc[:FINAL_END]
