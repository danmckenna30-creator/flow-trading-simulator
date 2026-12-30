"""Which delivery month a futures trade is in, and when it moves to the next one.

Yahoo's GC=F and the like are whichever month Yahoo picks, and it can flip between two of them. A trade here follows its own
fixed timetable instead. On the roll day it sells the old month and buys the next at that day's closing prices, keeping the same
pounds in the trade.
"""
from __future__ import annotations

import pandas as pd

from .paper import SETTLED, Market

START = pd.Timestamp("2026-12-18")                 # nothing before this is followed. The first account opened on 26 December 2026
ROLLED = pd.Timedelta(hours=22, minutes=30)        # UTC. US futures are shut then in winter, so the day's prices are all in
LETTERS = "FGHJKMNQUVXZ"
# The months people really trade, and the exchange. Others exist but hardly anyone is in them.
LISTED = {"GC=F": ("GJMQZ", "CMX"), "SI=F": ("HKNUZ", "CMX"), "HG=F": ("HKNUZ", "CMX"), "PL=F": ("FJNV", "NYM"), "CL=F": (LETTERS, "NYM"), "NG=F": (LETTERS, "NYM"),
          "ZC=F": ("HKNUZ", "CBT"), "ZW=F": ("HKNUZ", "CBT"), "ZS=F": ("FHKNX", "CBT"), "SB=F": ("HKNV", "NYB"), "KC=F": ("HKNUZ", "NYB"), "CT=F": ("HKNZ", "NYB"),
          "LE=F": ("GJMQVZ", "CME"), "ES=F": ("HMUZ", "CME"), "NQ=F": ("HMUZ", "CME"), "RTY=F": ("HMUZ", "CME"), "NKD=F": ("HMUZ", "CME"), "ZN=F": ("HMUZ", "CBT"),
          "ZB=F": ("HMUZ", "CBT"), "BZ=F": (LETTERS, "NYM")}      # Brent is only in Trade ideas
FRIDAY = {"ES=F": 3, "NQ=F": 3, "RTY=F": 3, "NKD=F": 2}      # which Friday of the month the share index contracts end on
AHEAD = 8                                          # trading days before the month starts, which is before anyone can be asked to deliver


def leaves(ticker: str, year: int, month: int) -> pd.Timestamp:
    """The day a trade gets out of this delivery month."""
    first = pd.Timestamp(year, month, 1)
    if ticker in FRIDAY:                           # the Thursday of the week before it ends
        return first + pd.Timedelta(days=(4 - first.dayofweek) % 7 + 7 * (FRIDAY[ticker] - 1) - 8)
    if ticker == "CL=F":                           # US oil ends around the 20th of the month before
        first = first - pd.DateOffset(months=1) + pd.Timedelta(days=19)
    if ticker == "BZ=F":                           # Brent ends a whole month before
        first = first - pd.DateOffset(months=1)
    return first - AHEAD * pd.offsets.BDay()


def timetable(ticker: str, start: pd.Timestamp, end: pd.Timestamp) -> list[tuple[pd.Timestamp, str]]:
    """Every contract held between two days, with the day it was moved into. The first one's day can be before the start."""
    months, exchange = LISTED[ticker]
    out, into = [], pd.Timestamp.min
    for at in pd.date_range(start - pd.DateOffset(months=14), end + pd.DateOffset(months=14), freq="MS"):
        letter = LETTERS[at.month - 1]
        if letter not in months:
            continue
        gone = leaves(ticker, at.year, at.month)
        if gone > start and into <= end:
            out.append((into, f"{ticker[:-2]}{letter}{at.year % 100:02d}.{exchange}"))
        into = gone
    return out


def needed(ticker: str, now: pd.Timestamp, back: int = 15, ahead: int = 0) -> list[str]:
    """The contracts to download. Older ones come from data/contracts.csv, because Yahoo deletes them."""
    today = now.tz_convert("UTC").tz_localize(None).normalize()
    return [c for _, c in timetable(ticker, max(today - pd.Timedelta(days=back), START), today + pd.Timedelta(days=ahead))]


def held_on(ticker: str, day: pd.Timestamp) -> str:
    """The contract for something started on this day."""
    return timetable(ticker, day, day)[-1][1]


def after(ticker: str, contract: str) -> tuple[pd.Timestamp, str]:
    """The day this contract is rolled, and the one it's rolled into."""
    code = contract.split(".")[0]
    gone = leaves(ticker, 2000 + int(code[-2:]), LETTERS.index(code[-3]) + 1)
    return gone, held_on(ticker, gone)


def month(contract: str) -> str:
    """GCG27.CMX is February 2027."""
    letter, year = contract.split(".")[0][-3], contract.split(".")[0][-2:]
    return f"{pd.Timestamp(2000, LETTERS.index(letter) + 1, 1):%B} 20{year}"


def follow(ticker: str, closes: dict[str, pd.Series], bars: dict[str, pd.DataFrame], now: pd.Timestamp) -> Market | None:
    """One line of real prices, each from the contract held at the time, with what each roll did to the price.

    A roll waits up to two days for both closing prices. After that it uses the last day that has both. If there's no such day, or the
    contract held now has no prices, there's nothing to follow.
    """
    today = now.tz_convert("UTC").tz_localize(None)
    plan = [(into, c) for into, c in timetable(ticker, START, today.normalize()) if into == pd.Timestamp.min or into <= START or into + ROLLED <= today]
    held, rolls = [], []
    for into, c in plan:
        if not held:
            held.append((None, c))
            continue
        old, new = closes.get(held[-1][1]), closes.get(c)
        both = old.index.intersection(new.index) if old is not None and new is not None else pd.DatetimeIndex([])
        both = both[(both <= into) & (both > into - pd.Timedelta(days=8))]
        if (not len(both) or both[-1] != into) and today < into + pd.Timedelta(days=2):
            break                                  # not both in yet
        if not len(both):
            return None
        at = (into + ROLLED).tz_localize("UTC")
        rolls.append((at, float(old[both[-1]] / new[both[-1]]), held[-1][1], c))
        held.append((at, c))
    nothing = pd.DataFrame({"Open": [], "Close": []}, pd.DatetimeIndex([], tz="UTC"), dtype=float)
    days, through = [], []
    for k, (at, c) in enumerate(held):
        until = held[k + 1][0] if k + 1 < len(held) else None
        d, b = closes.get(c, pd.Series(dtype=float, index=pd.DatetimeIndex([]))), bars.get(c, nothing)
        stamp = d.index.tz_localize("UTC") + SETTLED
        days.append(d[(stamp >= at if at is not None else stamp == stamp) & (stamp < until if until is not None else stamp == stamp)])
        through.append(b[(b.index >= at if at is not None else b.index == b.index) & (b.index < until if until is not None else b.index == b.index)])
    daily, line = pd.concat(days), pd.concat(through)
    if not len(days[-1]) and not len(through[-1]) or daily.empty:
        return None
    out = Market.at(daily, line, now)
    out.rolls, out.contract = tuple(rolls), held[-1][1]
    return out
