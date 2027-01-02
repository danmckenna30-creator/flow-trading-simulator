"""The momentum rule with two changes: keep the risk steady, and get out once the year turns. Each can be on or off.

The rules are in NOTES.md, section 12, and were written before any of this was run. Signals, first sizes and costs are simple.py's.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import simple

VERSIONS = {"Old rule": (False, False), "Steady risk": (True, False), "New exit": (False, True), "Both": (True, True)}       # (steady, new exit)
OFF_BY = 0.25          # how far out a trade's size has to be before it's changed
KINDS = {"Currencies": ["Euro", "Pound", "Yen", "Australian dollar", "Canadian dollar", "Swiss franc", "New Zealand dollar", "Mexican peso"],
         "Bonds": ["US 2-year", "US 5-year", "US 10-year", "US 20-year"],
         "Shares": ["S&P 500", "Nasdaq 100", "Nikkei 225", "FTSE 100", "DAX", "CAC 40", "Hang Seng", "Russell 2000"]}
AT_ONCE = 200          # random versions worked out together, to keep the memory down


# ── The rule ───────────────────────────────────────────────────────────────

def side(price: pd.Series, new_exit: bool) -> pd.Series:
    """+1 bought, -1 sold, 0 out. Decided at each close using nothing after it.

    The new exit gets out once the last year is flat or against you, and stays out until the strength is past the line again.
    """
    old = simple.side(price)
    if not new_exit:
        return old
    s, year = simple.strength(price), np.log(price / price.shift(simple.LOOKBACK))
    call = np.where(s >= simple.LINE, 1.0, np.where(s <= -simple.LINE, -1.0, np.where(old * year <= 0, 0.0, np.nan)))
    return pd.Series(call, price.index).ffill().fillna(0.0)


def month_ends(days: pd.DatetimeIndex) -> np.ndarray:
    """Where the last trading day of each month is. The final day doesn't count, because we can't see that the month is over."""
    month = days.year * 12 + days.month
    return np.flatnonzero(np.diff(month))


def pounds(p: np.ndarray, units: np.ndarray) -> np.ndarray:
    """Pounds made each day after costs. units is what's held after each close, minus if sold. Both can have many rows."""
    out = np.zeros(np.broadcast_shapes(p.shape, units.shape))
    out[..., 1:] = units[..., :-1] * np.diff(p) - simple.COST * p[1:] * np.abs(np.diff(units))
    out[..., 0] = -simple.COST * p[0] * np.abs(units[..., 0])
    return out


def trades(price: pd.Series, sides, steady: bool) -> list[dict]:
    """simple.trades, with the pounds each one makes a day. resized is the closes where the size changed."""
    p, usual, found = price.to_numpy(), simple.normal_month(price), simple.trades(price, np.asarray(sides))
    ends = month_ends(price.index) if steady else []
    for t in found:
        a, b = t["enter"], t["leave"]
        units, t["resized"] = np.full(b - a + 1, t["size"] / p[a]), []
        units[-1] = 0.0
        for m in ends:
            if a <= m < b - 1 and usual[m] > 0:
                target = simple.WORTH / usual[m]
                if abs(units[m - a] * p[m] / target - 1) > OFF_BY:
                    units[m + 1 - a:-1] = target / p[m + 1]
                    t["resized"].append(int(m + 1))
        t["pounds"] = pounds(p[a:b + 1], t["side"] * units)
        t["made"] = float(t["pounds"].sum())
    return found


def daily(price: pd.Series, sides, steady: bool) -> pd.Series:
    """Pounds made each day after costs."""
    return add_up(price, trades(price, sides, steady))


def add_up(price: pd.Series, found: list[dict]) -> pd.Series:
    out = np.zeros(len(price))
    for t in found:
        out[t["enter"]:t["leave"] + 1] += t["pounds"]
    return pd.Series(out, price.index)


# ── Many random versions at once ───────────────────────────────────────────

def moved(sides: np.ndarray, first: int, shifts: np.ndarray) -> np.ndarray:
    """One row for each shift: the same sides, moved that many days from first onwards and wrapped round."""
    n = len(sides) - first
    out = np.tile(sides, (len(shifts), 1))
    out[:, first:] = sides[first:][(np.arange(n) - np.asarray(shifts)[:, None]) % n]
    return out


def many(price: pd.Series, rows: np.ndarray, steady: bool) -> np.ndarray:
    """daily for lots of sides at once, one in each row. The same pounds, much faster."""
    p, usual, days = price.to_numpy(), simple.normal_month(price), len(price)
    known = usual > 0
    worth = np.divide(simple.WORTH, usual, out=np.zeros(days), where=known)
    first_size = np.zeros(days)                                   # units bought by a signal seen at each close. None if there's no day left to hold it
    first_size[:-2] = worth[:-2] / p[1:-1]
    seen = np.maximum.accumulate(np.where(np.diff(rows, axis=1, prepend=0.0) != 0, np.arange(days), 0), axis=1)       # the signal each day belongs to
    size = first_size[seen]
    if steady:
        ends = month_ends(price.index)
        ends = ends[(ends >= 1) & (ends < days - 2)]
        now, trade = np.zeros(len(rows)), np.full(len(rows), -1)
        for m, after in zip(ends, [*ends[1:], days]):
            held = seen[:, m - 1]
            now = np.where(held == trade, now, first_size[held])
            trade = held
            if known[m]:
                out = (seen[:, m] == held) & (now > 0) & (np.abs(now * p[m] / worth[m] - 1) > OFF_BY)
                now = np.where(out, worth[m] / p[m + 1], now)
            size[:, m:after] = np.where(seen[:, m:after] == trade[:, None], now[:, None], size[:, m:after])
    units = np.zeros(rows.shape)
    units[:, 1:-1] = (rows * size)[:, :-2]                        # seen at one close, done at the next, and out by the final one
    return pounds(p, units)


def by_month(price: pd.Series, rows: np.ndarray, steady: bool, months: pd.PeriodIndex) -> np.ndarray:
    """What each row makes in each month."""
    spot = (price.index.year * 12 + price.index.month).to_numpy() - (months[0].year * 12 + months[0].month)
    starts = np.flatnonzero(np.diff(spot, prepend=spot[0] - 1))
    starts = starts[spot[starts] >= 0]
    out = np.zeros((len(rows), len(months)))
    for k in range(0, len(rows), AT_ONCE):
        out[k:k + AT_ONCE, spot[starts]] = np.add.reduceat(many(price, rows[k:k + AT_ONCE], steady), starts, axis=1)
    return out


def random_bests(prices: dict[str, pd.Series], months: pd.PeriodIndex, sets: int, seed: int) -> np.ndarray:
    """The best Sharpe ratio of the four versions in each random set. A market's four versions are moved by the same number of days."""
    rng, total = np.random.default_rng(seed), np.zeros((len(VERSIONS), sets, len(months)))
    for price in prices.values():
        sides = {new: side(price, new).to_numpy() for new in (False, True)}
        if not sides[False].any():
            continue
        first = int(np.argmax(sides[False] != 0))
        shifts, which = np.unique(simple.fair_shifts(len(price) - first, rng, sets), return_inverse=True)         # the same shift always makes the same pounds
        rows = {new: moved(s, first, shifts) for new, s in sides.items()}
        for k, (steady, new) in enumerate(VERSIONS.values()):
            total[k] += by_month(price, rows[new], steady, months)[which]
    return sharpe(total).max(axis=0)


# ── The test ───────────────────────────────────────────────────────────────

def ratio(x: np.ndarray, axis: int = -1) -> np.ndarray:
    """Average over standard deviation. 0 if nothing ever happened."""
    mean, std = x.mean(axis=axis), x.std(axis=axis, ddof=1)
    return np.divide(mean, std, out=np.zeros_like(mean), where=std > 0)


def sharpe(monthly: np.ndarray) -> np.ndarray:
    return ratio(monthly) * np.sqrt(12)


def resample(monthly: pd.DataFrame, winner: str, draws: int, seed: int) -> tuple[float, dict]:
    """Whole quarters drawn at random, all versions together. Gives the chance the winner is luck, and what each change added with a 95% range."""
    quarter = monthly.groupby(monthly.index.asfreq("Q"))
    q, squares, count = quarter.sum().to_numpy(), monthly.pow(2).groupby(monthly.index.asfreq("Q")).sum().to_numpy(), quarter.size().to_numpy()
    pick = np.random.default_rng(seed).integers(len(q), size=(draws, len(q)))
    real = ratio(q, 0)[list(monthly).index(winner)]
    luck = float((ratio((q - q.mean(axis=0))[pick], 1).max(axis=1) >= real).mean())

    n = count[pick].sum(axis=1)[:, None]                          # the Sharpe ratio of the months in the quarters drawn
    mean = q[pick].sum(axis=1) / n
    var = (squares[pick].sum(axis=1) - n * mean ** 2) / (n - 1)
    fake = np.divide(mean, np.sqrt(var.clip(0)), out=np.zeros_like(mean), where=var > 0) * np.sqrt(12)
    true, old = sharpe(monthly.to_numpy().T), list(monthly).index("Old rule")
    changes = {}
    for k, name in enumerate(monthly):
        if k != old:
            low, high = np.percentile(fake[:, k] - fake[:, old], [2.5, 97.5])
            changes[name] = {"added": float(true[k] - true[old]), "low": float(low), "high": float(high)}
    return luck, changes


def run(prices: dict[str, pd.Series], sets: int = 5000, draws: int = 10_000, seed: int = 1) -> dict:
    """All four versions on every market. prices must already stop where the stretch being tested stops."""
    starts = [simple.strength(p).first_valid_index() for p in prices.values()]
    last = max(p.index[-1] for p in prices.values())
    months = pd.period_range(min(d for d in starts if d is not None), last, freq="M")
    versions, monthly = {}, pd.DataFrame(index=months)
    for name, (steady, new) in VERSIONS.items():
        found = {m: trades(p, side(p, new), steady) for m, p in prices.items()}
        total = pd.concat([add_up(prices[m], t) for m, t in found.items()], axis=1).fillna(0).sum(axis=1).sort_index()
        monthly[name] = total.groupby(total.index.to_period("M")).sum().reindex(months, fill_value=0.0)
        made = np.array([t["made"] for x in found.values() for t in x])
        versions[name] = {"total": float(made.sum()), "sharpe": float(sharpe(monthly[name].to_numpy())), "trades": len(made), "won": float((made > 0).mean()) if len(made) else 0.0,
                          "fall": float((total.cumsum() - total.cumsum().cummax().clip(lower=0)).min()), "best5": float(np.sort(made)[-5:].sum()),
                          "resized": sum(len(t["resized"]) for x in found.values() for t in x), "markets": {m: float(sum(t["made"] for t in x)) for m, x in found.items()}}
    winner = max(versions, key=lambda v: versions[v]["sharpe"])
    luck, changes = resample(monthly, winner, draws, seed)
    out = {"versions": versions, "winner": winner, "luck": luck, "changes": changes, "years": len(months) / 12, "to": str(last.date())}
    if sets:
        best = random_bests(prices, months, sets, seed)
        out |= {"beats": float((best < versions[winner]["sharpe"]).mean()), "fake": float(np.median(best)), "fake_high": float(np.percentile(best, 95))}
    return out


def passed(result: dict) -> bool:
    return bool(result["versions"][result["winner"]]["total"] > 0 and result["beats"] >= 0.95 and result["luck"] < 0.05)
