"""What you know, what to ask next, and what to learn next. Plain Python, no Streamlit.

Each lesson has a level from 0 to 5. A right answer moves it up, once a day at most, and it comes back after a longer gap each time. A wrong
one drops it two and brings it back tomorrow. Ticking a lesson as known starts it at 3, but it's tested straight away.
"""
from __future__ import annotations

import re
from collections import Counter

import numpy as np
import pandas as pd

from . import lessons as L
from .config import MARKET_PAGES

GAPS = [0, 1, 3, 7, 21, 45]                                      # days until it comes back, by level
TICKED, TOP, KEEP = 3, 5, 300
TOPIC_FOR = {"Bonds": "Rates maths", "Equities": "Signals and backtests", "Commodities": "Signals and backtests"}


def blank() -> dict:
    return {"level": {}, "ticked": [], "maths": [], "moves": []}


def tidy(state: dict | None) -> dict:
    """Whatever was saved, with anything missing filled in and lessons that no longer exist left out."""
    state = state if isinstance(state, dict) else {}
    out = blank() | {k: v for k, v in state.items() if k in blank() and isinstance(v, type(blank()[k]))}
    out["level"] = {s: x for s, x in out["level"].items() if s in L.BY_SLUG and isinstance(x, dict)}
    out["ticked"] = [s for s in out["ticked"] if s in L.BY_SLUG]
    return out


def date(day: pd.Timestamp) -> str:
    return day.date().isoformat()


def level(state: dict, slug: str) -> int:
    return int(state["level"].get(slug, {}).get("at", TICKED if slug in state["ticked"] else 0))


def words(state: dict, slug: str) -> str:
    if slug not in state["level"]:
        return "Ticked, not tested" if slug in state["ticked"] else "New"
    return ("Learning", "Learning", "Learning", "Getting there", "Getting there", "Solid")[level(state, slug)]


def tick(state: dict, known: list[str]):
    """Only for ones that haven't been tested. A test result counts for more than a tick."""
    state["ticked"] = [s for s in known if s in L.BY_SLUG]


def record(state: dict, slug: str, right: bool, today: pd.Timestamp):
    x = state["level"].setdefault(slug, {"at": level(state, slug), "right": 0, "asked": 0, "up": ""})
    x["asked"] += 1
    x["right"] += int(right)
    if right and x["up"] != date(today):
        x["at"], x["up"] = min(x["at"] + 1, TOP), date(today)
        x["due"] = date(today + pd.Timedelta(days=GAPS[x["at"]]))
    elif not right:
        x["at"], x["due"] = max(x["at"] - 2, 1), date(today + pd.Timedelta(days=1))


def due(state: dict, today: pd.Timestamp) -> list[str]:
    """Lessons to test now: ticked but never tested, then ones whose time has come, weakest first."""
    untested = [s for s in state["ticked"] if s not in state["level"]]
    back = [s for s, x in state["level"].items() if x.get("due", "") <= date(today)]
    return untested + sorted(back, key=lambda s: (level(state, s), state["level"][s].get("due", "")))


# ── What you're into ───────────────────────────────────────────────────────

def tastes(accounts: list[dict], ideas: list[dict], kind_of, ticker_of) -> dict:
    """What you trade, from your own orders and ideas: how many of each kind, and the market you trade most that has a page."""
    names = [o["market"] for a in accounts for o in (a or {}).get("orders", []) if o.get("took", True)]
    kinds = Counter(kind_of(n) for n in names)
    pages = {i.ticker: i.name for i in MARKET_PAGES.values()} | {"ES=F": "S&P 500", "NQ=F": "NASDAQ 100", "VUKG.L": "FTSE 100"}
    markets = Counter(pages[t] for n in names if (t := ticker_of(n)) in pages)
    markets.update(i["asset"] for i in ideas if i.get("asset") in MARKET_PAGES)
    return {"kinds": kinds, "market": markets.most_common(1)[0][0] if markets else "", "trades": len(names)}


def ready(state: dict, slug: str) -> bool:
    return all(level(state, n) >= 2 for n in L.BY_SLUG[slug].needs)


def suggest(state: dict, liked: dict, today: pd.Timestamp) -> tuple[L.Lesson, str] | None:
    """The one lesson to do next, and why."""
    weak = [s for s, x in state["level"].items() if x["at"] <= 2 and x["asked"] > x["right"]]
    if weak:
        slug = min(weak, key=lambda s: (level(state, s), state["level"][s]["right"] / state["level"][s]["asked"]))
        x = state["level"][slug]
        return L.BY_SLUG[slug], f"You've got {x['right']} of {x['asked']} right on this one so far."
    fresh = [x for x in L.LESSONS if level(state, x.slug) == 0 and ready(state, x.slug)]
    if not fresh:
        return None
    top = next((k for k, n in (liked.get("kinds") or Counter()).most_common() if k in TOPIC_FOR), None)
    mine = [x for x in fresh if top and x.topic == TOPIC_FOR[top]]
    if mine:
        return mine[0], f"{top} are what you trade most, and this is the next step for them."
    started = [x for x in fresh if x.needs]
    if started:
        return started[0], f"It follows on from {L.BY_SLUG[started[0].needs[0]].name.lower()}, which you've done."
    return fresh[0], "It's a good place to start, because the others build on it."


def summary(state: dict, today: pd.Timestamp) -> str:
    solid = sum(words(state, x.slug) == "Solid" for x in L.LESSONS)
    begun = sum(level(state, x.slug) > 0 for x in L.LESSONS)
    waiting = len(due(state, today))
    if not begun:
        return "16 short lessons. Each one has something to play with, today's numbers and somewhere in the app to use it.".replace("16", str(len(L.LESSONS)))
    return f"You've started {begun} of {len(L.LESSONS)} and {solid} {'is' if solid == 1 else 'are'} solid." + (f" {waiting} {'is' if waiting == 1 else 'are'} ready to test again." if waiting else " Nothing's due for a test today.")


# ── Asking ─────────────────────────────────────────────────────────────────

def shuffled(q: L.Choice, rng) -> list[str]:
    return [q.options[k] for k in rng.permutation(len(q.options))]


def round_of(state: dict, n: int, rng, today: pd.Timestamp) -> list[tuple[str, object]]:
    """Questions on what's due, then on anything started, weakest first. Each is (lesson, question), and about one in three is a sum."""
    first = due(state, today)
    rest = sorted((x.slug for x in L.LESSONS if level(state, x.slug) > 0 and x.slug not in first), key=lambda s: level(state, s))
    order = (first + rest) or [x.slug for x in L.LESSONS if not x.needs]
    out, used = [], set()
    for k in range(n * 6):
        if len(out) == n:
            break
        x = L.BY_SLUG[order[k % len(order)]]
        q = x.sum(rng) if rng.random() < .35 else x.questions[int(rng.integers(len(x.questions)))]
        if q.ask not in used:
            used.add(q.ask)
            out.append((x.slug, q))
    return out


def number(text: str) -> float | None:
    """Reads 3/8, 12.5%, £1,200, -40 or 1.2k. None if it isn't a number."""
    t = re.sub(r"[£$€,%\s]|bp|m$", "", str(text).lower().replace("−", "-").replace("–", "-"))
    try:
        if "/" in t:
            a, b = t.split("/")
            return float(a) / float(b)
        return float(t[:-1]) * 1000 if t.endswith("k") else float(t)
    except (ValueError, ZeroDivisionError):
        return None


def marked(q: L.Sum, text: str) -> bool:
    x = number(text)
    if x is None or not np.isfinite(x):
        return False
    near = abs(x - q.answer) <= q.within + 1e-9
    return near or (q.unit == "%" and "/" in str(text) and abs(x * 100 - q.answer) <= q.within + 1e-9)          # 3/8 when it asks for a %


# ── Interview questions ────────────────────────────────────────────────────

def area_scores(scores: list[dict]) -> dict[str, float]:
    frame = pd.DataFrame(scores)
    return frame.groupby("category")["score"].mean().to_dict() if len(frame) else {}


def interview(bank: list[dict], scores: list[dict], n: int, rng, today: pd.Timestamp) -> list[dict]:
    """Ones you got 5 or less on at least three days ago come back first. Then ones you haven't had, more from your weaker areas. Then the oldest."""
    last, average = {}, area_scores(scores)
    for s in scores:
        last[s["question"]] = s
    old = date(today - pd.Timedelta(days=3))
    again = [q for q in bank if (s := last.get(q["q"][:60])) and s["score"] <= 5 and s.get("day", "") <= old]
    unseen = [q for q in bank if q["q"][:60] not in last]
    weight = np.array([max(11 - average.get(q["category"], 6), 1) for q in unseen], dtype=float)
    picked = again[:max(1, n // 2)] if again else []
    need = min(n - len(picked), len(unseen))
    if need > 0:
        picked += [unseen[k] for k in rng.choice(len(unseen), need, replace=False, p=weight / weight.sum())]
    if len(picked) < n:
        picked += sorted((q for q in bank if q not in picked), key=lambda q: last.get(q["q"][:60], {}).get("day", ""))[:n - len(picked)]
    return picked
