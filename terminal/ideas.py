"""Scoring trade ideas against real prices. Plain Python, no Streamlit."""
from __future__ import annotations

import pandas as pd

from algo_lab import contracts

HORIZON_DAYS = {"Intraday": 1, "1-3 Days": 4, "1-2 Weeks": 14, "1 Month": 31, "3+ Months": 120}


def check_levels(direction: str, entry: float, target: float, stop: float) -> str | None:
    """Return what is wrong with the levels, or None if they make sense."""
    if min(entry, target, stop) <= 0:
        return "Entry, target and stop all need to be above zero."
    if direction == "BUY" and not stop < entry < target:
        return "For a buy, the stop goes below the entry and the target above it."
    if direction == "SELL" and not target < entry < stop:
        return "For a sell, the target goes below the entry and the stop above it."
    return None


def risk_reward(entry: float, target: float, stop: float) -> float:
    return round(abs(target - entry) / abs(entry - stop), 2) if entry != stop else 0.0


def pnl_pct(direction: str, entry: float, price: float) -> float:
    return round((price / entry - 1) * 100 * (1 if direction == "BUY" else -1), 2)


def score(idea: dict, bars: pd.DataFrame) -> dict:
    """Update an open idea using every daily high and low since it was added.

    Version 1 looked only at the latest price, so a stop that was hit and then
    recovered between visits was missed. If one day touches both levels we can't
    tell which came first, so we count it as a loss. The entry day is judged on
    its close only, because its high or low may have come before the entry.
    """
    if idea.get("status") != "Open" or bars.empty:
        return idea
    idea, buy = dict(idea), idea["direction"] == "BUY"
    entry, target, stop = (float(idea[k]) for k in ("entry_price", "target", "stop"))
    added = pd.Timestamp(idea["date"]).normalize()

    for day, bar in bars[bars.index >= added].iterrows():
        low, high = (bar["Close"], bar["Close"]) if day == added else (bar["Low"], bar["High"])
        hit_stop = low <= stop if buy else high >= stop
        hit_target = high >= target if buy else low <= target
        if hit_stop or hit_target:
            level = stop if hit_stop else target
            idea.update(status="❌ Lost" if hit_stop else "✅ Won", closed=day.date().isoformat(),
                        current_price=level, pnl_pct=pnl_pct(idea["direction"], entry, level))
            return idea
    last = float(bars["Close"].iloc[-1])
    idea.update(current_price=last, pnl_pct=pnl_pct(idea["direction"], entry, last))
    return idea


# ── Futures ────────────────────────────────────────────────────────────────
# A commodity idea belongs to one delivery month, saved as "contract". On the roll day its levels move to the next month by the gap
# between the two closing prices, so each stays the same % away. "first" keeps the levels as they were written down.

LEVELS = ("entry_price", "target", "stop")


class NoPrices(LookupError):
    """The contract's prices aren't there, so the idea can't be checked."""


def moved(idea: dict, by: float) -> dict:
    return idea | {k: float(idea[k]) * by for k in LEVELS}


def score_contract(idea: dict, ticker: str, bars_of, today: pd.Timestamp, latest_of=lambda contract: None) -> dict:
    """Update an open idea from its own contract, rolling it whenever that's due.

    bars_of gives a contract's daily highs, lows and closes. A roll waits up to two days for both closes, then uses the last day with both.
    """
    if idea.get("status") != "Open":
        return idea
    idea = dict(idea)
    while True:
        contract, bars = idea["contract"], bars_of(idea["contract"])
        gone, following = contracts.after(ticker, contract)
        due = today > gone
        start = pd.Timestamp(idea["rolled"]) + pd.Timedelta(days=1) if idea.get("rolled") else pd.Timestamp(idea["date"]).normalize()
        if bars.empty or not due and bars.index[-1] < today - pd.Timedelta(days=7):
            raise NoPrices(contract)
        idea = score(idea, bars[(bars.index >= start) & (bars.index <= gone)])
        if idea["status"] != "Open":
            return idea
        if due:
            new = bars_of(following)
            both = bars.index.intersection(new.index) if len(new) else bars.index[:0]
            both = both[(both <= gone) & (both > gone - pd.Timedelta(days=8))]
            if (not len(both) or both[-1] != gone) and today < gone + pd.Timedelta(days=3):
                return idea
            if not len(both):
                raise NoPrices(following)
            by = float(new["Close"][both[-1]] / bars["Close"][both[-1]])
            idea.setdefault("first", {k: idea[k] for k in LEVELS} | {"contract": contract})
            idea = moved(idea, by) | {"contract": following, "rolled": gone.date().isoformat()}
            continue
        last = latest_of(contract)
        if last:
            idea.update(current_price=last, pnl_pct=pnl_pct(idea["direction"], float(idea["entry_price"]), last))
        return idea


def pinned(idea: dict, ticker: str, bars_of, yahoo: pd.DataFrame) -> dict | None:
    """An idea from before contracts were saved, put in the contract it would have been in. None if there aren't prices to do it.

    Its levels may have been written down in a different month, so they're moved by the gap on the day it was added. They're left alone
    if the entry is already nearer to this contract's price than to Yahoo's.
    """
    day = pd.Timestamp(idea["date"]).normalize()
    contract = contracts.held_on(ticker, day)
    real = bars_of(contract)
    if real.empty or yahoo.empty or real.index[0] > day:
        return None
    shared = real.index.intersection(yahoo.index)
    shared = shared[(shared >= day) & (shared <= day + pd.Timedelta(days=4))]
    if not len(shared):
        return None
    a, b, entry = float(real["Close"][shared[0]]), float(yahoo["Close"][shared[0]]), float(idea["entry_price"])
    by = a / b if abs(a / b - 1) > 0.0005 and abs(entry / b - 1) < abs(entry / a - 1) else 1.0
    out = moved(idea, by) | {"contract": contract}
    return out | {"first": {k: idea[k] for k in LEVELS} | {"contract": ""}} if by != 1 else out


def reopened(idea: dict, ticker: str, bars_of, yahoo: pd.DataFrame) -> dict | None:
    """A closed idea, put back in its real contract, if its stop or target wasn't reached there by the day it closed. None if it was."""
    if idea.get("contract") or not idea.get("closed"):
        return None
    fresh = pinned({k: v for k, v in idea.items() if k != "closed"} | {"status": "Open"}, ticker, bars_of, yahoo)
    if fresh is None:
        return None
    checked = score_contract(fresh, ticker, lambda c: (lambda x: x[x.index <= pd.Timestamp(idea["closed"])] if len(x) else x)(bars_of(c)), pd.Timestamp(idea["closed"]))
    return checked if checked["status"] == "Open" else None


def past_horizon(idea: dict, today: pd.Timestamp | None = None) -> bool:
    days = HORIZON_DAYS.get(idea.get("horizon"), 120)
    return (today or pd.Timestamp.now()) > pd.Timestamp(idea["date"]) + pd.Timedelta(days=days)


def summary(ideas: list[dict]) -> dict:
    """Hit rate alone misleads, so report the average result in units of risk (R)."""
    closed = [i for i in ideas if i["status"] != "Open"]
    won = [i for i in closed if "Won" in i["status"]]
    r = [i["risk_reward"] if "Won" in i["status"] else -1.0 for i in closed]
    return {"open": len(ideas) - len(closed), "won": len(won), "lost": len(closed) - len(won),
            "hit_rate": len(won) / len(closed) if closed else None,
            "average_r": sum(r) / len(r) if r else None}
