"""Putting different lines on one chart. Plain Python, no Streamlit.

Prices become a % change from the same day, so gold in dollars and the FTSE in points can share a scale. Yields and spreads keep
their real level on a second scale, because 4% to 5% is a rise of a whole point and not of 25%.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .config import MARKET_PAGES
from .detail import since
from .rates import RATES, size

MOST, ENOUGH = 5, 15                                            # lines on a chart, and days needed before saying how closely two move
CHOICES = [*MARKET_PAGES, *(n for n, r in RATES.items() if r.unit)]       # the weekly credit score has no daily moves to compare
SLUGS = {(MARKET_PAGES.get(n) or RATES[n]).slug: n for n in CHOICES}


@dataclass
class Picture:
    prices: dict                                                # name: % change since the start
    rates: dict                                                 # name: level, or the change in bp if they aren't all in one unit
    unit: str                                                   # the unit for the rates
    start: pd.Timestamp
    held_back: str                                              # the line that made it start later than asked, if one did
    change: dict                                                # name: (number, text)
    links: dict                                                 # name: how closely it moves with the first one, if there's enough to go on


def is_rate(name: str) -> bool:
    return name in RATES


def together(lines: dict[str, pd.Series], span: str) -> Picture | None:
    """All the lines over one period, from the first day they all have. None if they never overlap."""
    lines = {n: s.dropna() for n, s in lines.items() if len(s.dropna()) > 1}
    if not lines:
        return None
    asked = min(since(s, span).index[0] for s in lines.values())
    shared = pd.concat(lines, axis=1, join="inner").dropna()
    shared = shared[(shared.index >= asked) & (shared[[n for n in lines if not is_rate(n)]] > 0).all(axis=1)]
    if len(shared) < 2:
        return None
    start = shared.index[0]
    last_to_begin = max(lines, key=lambda n: lines[n].index[0])
    held_back = last_to_begin if lines[last_to_begin].index[0] > asked + pd.Timedelta(days=7) else ""
    cut = {n: s[s.index >= start] for n, s in lines.items()}
    units = {RATES[n].unit for n in cut if is_rate(n)}
    unit = units.pop() if len(units) == 1 else "bp" if units else ""
    mixed = len({RATES[n].unit for n in cut if is_rate(n)}) > 1
    prices = {n: (s / s.iloc[0] - 1) * 100 for n, s in cut.items() if not is_rate(n)}
    rates = {n: (s - s.iloc[0]) * size(RATES[n].unit) if mixed else s for n, s in cut.items() if is_rate(n)}
    change = {}
    for n, s in cut.items():
        x = (s.iloc[-1] - s.iloc[0]) * size(RATES[n].unit) if is_rate(n) else (s.iloc[-1] / s.iloc[0] - 1) * 100
        change[n] = (x, f"{x:+.0f}bp" if is_rate(n) else f"{x:+.1f}%")
    first, *others = lines
    return Picture(prices, rates, unit, start, held_back, change, {n: r for n in others if (r := link(first, cut[first], n, cut[n])) is not None})


def link(a: str, x: pd.Series, b: str, y: pd.Series) -> float | None:
    """The correlation of daily moves, on days both were published. Never of the levels."""
    both = pd.concat([x, y], axis=1, join="inner").dropna()
    moves = pd.concat([both.iloc[:, k].diff() if is_rate(n) else both.iloc[:, k].pct_change() for k, n in enumerate((a, b))], axis=1).dropna()
    r = moves.iloc[:, 0].corr(moves.iloc[:, 1]) if len(moves) >= ENOUGH else float("nan")
    return None if pd.isna(r) else float(r)


def words(r: float | None) -> str:
    if r is None:
        return "Too few days to say"
    if abs(r) < .2:
        return "No real link"
    close = "closely" if abs(r) >= .7 else "fairly closely" if abs(r) >= .4 else "loosely"
    return f"Together, {close}" if r > 0 else f"Opposite, {close}"


def pairs(table: pd.DataFrame, most: int = 4) -> list[tuple[str, str, float]]:
    """The strongest links in a correlation table."""
    names = list(table)
    found = [(a, b, table.loc[a, b]) for k, a in enumerate(names) for b in names[k + 1:] if pd.notna(table.loc[a, b])]
    return sorted(found, key=lambda p: -abs(p[2]))[:most]
