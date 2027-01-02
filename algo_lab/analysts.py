"""Do analysts back up the momentum rule? A label on each company's signal, and a running score of whether the label helps.

The label never changes a signal or a trade. NOTES.md, section 9, has the rules, which were written before there were any results.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import movers, speed, stage

MOVED = 2.0                     # % a forecast has to change by in 90 days to count as up or down
FEWEST = 3                      # analysts
JUMP = 2.0                      # times bigger or smaller between two readings is more likely to be bad data
KEEP = 7                        # days an old reading can stand in when a new one doesn't load
AFTER = {"d5": 5, "m1": 21, "m3": 63}           # trading days
WANTED = 100                    # finished signals in each group before looking at blending the two
BACKED, NOT, NONE = "Backed", "Not backed", "No data"


def read(points: list[float], people: float) -> dict | None:
    """How next year's profit forecast has changed. points are now, 7, 30, 60 and 90 days ago. None if it can't be trusted."""
    if len(points) != 5 or not np.all(np.isfinite([*points, people])) or people < FEWEST or 0 in points:
        return None
    if any(a > 0 and b > 0 and not 1 / JUMP <= a / b <= JUMP for a, b in zip(points, points[1:])):
        return None
    now, before = points[0], points[-1]
    return {"change": round((now - before) / abs(before) * 100, 1), "people": int(people), "loss": bool(before < 0)}


def label(forecast: dict | None, side: float) -> str:
    if not forecast or not side:
        return NONE
    return BACKED if side * forecast["change"] > MOVED else NOT


def explain(forecast: dict | None) -> str:
    if not forecast:
        return "There aren't enough analyst forecasts for this one, or they don't look right."
    x, who = forecast["change"], f"across {forecast['people']} analysts"
    if abs(x) <= MOVED:
        return f"Next year's profit forecast has barely changed in 90 days, {who}."
    if forecast["loss"]:
        return f"It was forecast to lose money next year, and that forecast has got {'better' if x > 0 else 'worse'} over 90 days, {who}."
    return f"Next year's profit forecast is {'up' if x > 0 else 'down'} {abs(x):.0f}% in 90 days, {who}."


# ── The running score ──────────────────────────────────────────────────────

def new_signals(rows: dict[str, dict], calls: dict[str, tuple[int, str | None]], after: str, today: str, log: list[dict]) -> list[dict]:
    """Signals since the last night this ran, with the label they had then. It's never changed afterwards."""
    had, out = {(s["ticker"], s["since"]) for s in log}, []
    for ticker, r in rows.items():
        side, since = calls[ticker]
        if side and since and since[0] != "<" and since > after and (ticker, since) not in had:
            f = r.get("forecast")
            out.append({"ticker": ticker, "name": r["name"], "side": side, "since": since, "seen": today, "label": label(f, side), "change": f["change"] if f else None,
                        "shape": movers.shape(r, side), "people": f["people"] if f else None, "month": r.get("month")})
    return out


def follow(log: list[dict], price: dict[str, pd.Series]) -> list[dict]:
    """How each signal has done, in points better than the typical company in the same country.

    It gets in at the first close after the night it was saved. A result is kept once it's in. A signal is dropped if
    the close that caused it turned out to be wrong.
    """
    uk = lambda t: t.endswith(".L")
    frames = {k: pd.DataFrame({t: p for t, p in price.items() if uk(t) == k}).sort_index().ffill(limit=5) for k in (True, False)}
    out = []
    for s in log:
        p = price.get(s["ticker"])
        if p is None or all(k in s for k in AFTER):
            out.append(s)
            continue
        if pd.Timestamp(s["since"]) not in p.index and not any(k in s for k in AFTER):
            continue
        later, s, every = p[p.index > pd.Timestamp(s["seen"])], dict(s), frames[uk(s["ticker"])]
        for k, days in AFTER.items():
            if k not in s and len(later) > days:
                start, end = later.index[0], later.index[days]
                typical = float((every.loc[end] / every.loc[start] - 1).median())
                s[k] = round(s["side"] * (float(later.iloc[days] / later.iloc[0]) - 1 - typical) * 100, 2)
        out.append(s)
    return out


LABEL = {BACKED: lambda s: s["label"] == BACKED, NOT: lambda s: s["label"] == NOT, NONE: lambda s: s["label"] == NONE}
SHAPE = {stage.STEADY: lambda s: s.get("shape") == stage.STEADY, stage.JUMPY: lambda s: s.get("shape") == stage.JUMPY}
COVER = {f"{speed.COVERED} or more analysts": lambda s: (s.get("people") or 0) >= speed.COVERED, "Fewer": lambda s: 0 < (s.get("people") or 0) < speed.COVERED}


def score(log: list[dict], groups: dict = LABEL) -> list[dict]:
    """How each group of signals has done. groups says which signals are in which."""
    out = []
    for group, belongs in groups.items():
        mine = [s for s in log if belongs(s)]
        done = {k: [s[k] for s in mine if k in s] for k in AFTER}
        out.append({"group": group, "signals": len(mine)} | {k: float(np.mean(v)) if v else None for k, v in done.items()} | {f"{k}_done": len(v) for k, v in done.items()})
    return out


def ready(log: list[dict], groups: dict = LABEL) -> bool:
    return all(g["m3_done"] >= WANTED for g in score(log, groups) if g["group"] != NONE)
