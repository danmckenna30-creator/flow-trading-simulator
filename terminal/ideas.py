"""Scoring trade ideas against real prices. Plain Python, no Streamlit."""
from __future__ import annotations

import pandas as pd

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
