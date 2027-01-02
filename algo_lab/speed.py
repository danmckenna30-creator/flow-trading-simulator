"""How long companies take to price in a big news day. Each one starts from its group, and is nudged towards its own record.

Rules are in NOTES.md, section 11. Measured by scripts/update_movers.py about once a month and kept in data/speed.json.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import stage

AFTER = (1, 5, 10, 20, 40, 60)        # trading days
COVERED = 10           # analysts
OLDER, NEWER = 2.0, 1.65              # standard errors a group's drift needs in each half of the years
MOST_IN = 0.9          # of the average move
RECENT = 63            # trading days a big news day stays worth mentioning
STALE = 30             # days before it's measured again


def group(ticker: str, people: float | None) -> str:
    return ("UK" if ticker.endswith(".L") else "US") + (", well covered" if (people or 0) >= COVERED else ", less covered")


def against_market(price: dict[str, pd.Series]) -> dict[bool, pd.DataFrame]:
    """Daily log moves less the middle company's in the same country. True is the UK."""
    out = {}
    for uk in (True, False):
        mine = {t: p for t, p in price.items() if t.endswith(".L") == uk}
        if mine:
            r = np.log(pd.DataFrame(mine).sort_index()).diff()
            r = r[r.notna().sum(axis=1) >= .5 * r.shape[1]]                  # a day most of them traded
            out[uk] = r.sub(r.median(axis=1), axis=0)
    return out


def news_days(moves: dict[bool, pd.DataFrame]) -> pd.DataFrame:
    """Every big news day with 60 trading days after it: the move that day, and how much further it went the same way."""
    rows = []
    for frame in moves.values():
        filled = frame.fillna(0).cumsum().to_numpy()
        for k, t in enumerate(frame):
            r = frame[t]
            for i in np.flatnonzero(stage.jumps(r).to_numpy()):
                if i + AFTER[-1] < len(r):
                    way = np.sign(r.iloc[i])
                    rows.append((t, r.index[i], abs(r.iloc[i]) * 100, *(way * (filled[i + h, k] - filled[i, k]) * 100 for h in AFTER)))
    return pd.DataFrame(rows, columns=["ticker", "day", "first", *AFTER])


def mean_and_error(x: pd.Series, day: pd.Series) -> tuple[float, float]:
    """The average, and its standard error with everything in the same month counted together."""
    gap = (x - x.mean()).groupby(day.dt.to_period("M").to_numpy()).sum()
    return float(x.mean()), float(np.sqrt((gap ** 2).sum()) / len(x))


def days_to_price(first: float, later: list[float]) -> int:
    """The first checkpoint with 90% of the average move in. 0 is on the day."""
    whole = first + later[-1]
    return next((h for h, x in zip((0, *AFTER), (0.0, *later)) if first + x >= MOST_IN * whole), AFTER[-1])


def spread(found: pd.DataFrame) -> float | None:
    """How many news days of its own a company needs to count as much as its group. None if they can't be told apart."""
    own = found.groupby("ticker")[AFTER[-1]].agg(["mean", "var", "count"]).query("count >= 5")
    if len(own) < 20:
        return None
    noise = float(np.average(own["var"], weights=own["count"] - 1))
    real = float(own["mean"].var() - (noise / own["count"]).mean())
    return noise / real if real > 0 else None


def measure(price: dict[str, pd.Series], people: dict[str, float | None], today: str) -> dict:
    """Every group's curve, and the time each company takes."""
    found = news_days(against_market(price))
    found["group"] = [group(t, people.get(t)) for t in found["ticker"]]
    groups, companies = {}, {}
    for name, mine in found.groupby("group"):
        middle = mine["day"].min() + (mine["day"].max() - mine["day"].min()) / 2
        halves = [mean_and_error(x[AFTER[-1]], x["day"]) for x in (mine[mine["day"] <= middle], mine[mine["day"] > middle])]
        slow = all(e > 0 and m >= need * e for (m, e), need in zip(halves, (OLDER, NEWER)))
        curve, first, k = [float(mine[h].mean()) for h in AFTER], float(mine["first"].mean()), spread(mine)
        groups[name] = {"companies": int(mine["ticker"].nunique()), "news": len(mine), "first": round(first, 2), "curve": [round(x, 2) for x in curve],
                        "older": [round(x, 2) for x in halves[0]], "newer": [round(x, 2) for x in halves[1]], "slow": bool(slow), "k": round(k) if k else None,
                        "days": days_to_price(first, curve) if slow else 0}
        for t, own in mine.groupby("ticker"):
            w = len(own) / (len(own) + k) if slow and k else 0.0
            blend = [w * float(own[h].mean()) + (1 - w) * c for h, c in zip(AFTER, curve)]
            companies[t] = {"n": len(own), "own": round(w, 2), "days": days_to_price(w * float(own["first"].mean()) + (1 - w) * first, blend) if slow else 0}
    return {"date": today, "from": str(found["day"].min().date()), "groups": groups, "companies": companies}


def latest(price: dict[str, pd.Series]) -> dict[str, list]:
    """Each company's last big news day in the last three months: the date, and which way it went."""
    out = {}
    for frame in against_market(price).values():
        for t in frame:
            r = frame[t].dropna()
            hit = np.flatnonzero(stage.jumps(r).tail(RECENT).to_numpy())
            if len(hit):
                day = r.index[len(r) - min(RECENT, len(r)) + hit[-1]]
                out[t] = [str(day.date()), int(np.sign(r[day]))]
    return out


def clock(ticker: str, people: float | None, news: list | None, side: float, speeds: dict, today: pd.Timestamp) -> dict:
    """The company's last big news next to how long news like that takes. done means it's probably all in the price."""
    name = group(ticker, people)
    whole = speeds["groups"].get(name, {"days": 0, "slow": False})
    days = speeds["companies"].get(ticker, whole)["days"]
    if not news:
        return {"days": days, "since": None, "with": None, "done": True, "group": name}
    since = len(pd.bdate_range(news[0], today)) - 1
    return {"days": days, "since": since, "with": news[1] == side, "done": since >= days, "group": name}
