"""What's worth a message to your phone: what changed in the trading account since the last check. Rules are in NOTES.md.

It only ever reads the account. What it has already seen and told you is kept separately, so nothing is said twice.
"""
from __future__ import annotations

import pandas as pd

from . import paper, simple

RANK = {"": 0, simple.GONE: 1, simple.FLIPPED: 2}
SETTLE = 21            # days the momentum has to be back before losing it again is news. Otherwise a market sitting near zero would message every other day


def _day(when) -> str:
    return str(pd.Timestamp(when).date())


def _faded(health: str) -> str:
    return health if health in RANK else ""


def _momentum(name: str, way: str, health: str) -> dict:
    what = "The last year and the last three months are both against your trade now." if health == simple.FLIPPED else "The last year has turned against your trade."
    return {"market": name, "title": f"{name}: momentum {health.lower()}", "text": f"{what} Would you still {way} it today?"}


def check(markets: dict[str, paper.Market], account: dict, before: dict | None, now: pd.Timestamp) -> tuple[list[dict], dict]:
    """What to say, and what to remember for next time. before is what the last check remembered, or None the first time."""
    first, today = before is None, _day(now)
    markets = paper.ready(markets, account)
    if first or before.get("opened") != account["opened"]:                  # a new simulation starts afresh, quietly
        before = {"seen": {}, "told": {}}
    r, says = paper.results(markets, account, now), []
    seen, told = dict(before["seen"]), {}
    for name, market in markets.items():
        x, last = paper.reading(name, market, account), before["seen"].get(name)
        fresh = lambda day: last is not None and _day(day) > last            # noqa: B023  (only used in this loop)
        mine = [t for t in r["yours"] if t["market"] == name and t["path"] is not None]
        shut = [t for t in mine if t["ended"] in ("rule", "target") and fresh(t["left"])]
        signal = bool(x["side"]) and paper.followed(name, account) and fresh(x["since"])
        now_says = "buy" if x["side"] > 0 else "sell"
        for t in shut:
            made = f"{'made' if t['profit'] >= 0 else 'lost'} £{abs(t['profit']):,.2f} after costs"
            result = f"Your trade has closed. It {made}." if t["out"] else f"Your trade closes when the market next opens. So far it's {made}."
            if t["ended"] == "rule":
                says.append({"market": name, "title": f"{name}: the rule now says {now_says}", "text": result})
            else:
                says.append({"market": name, "title": f"{name}: take profit hit", "text": result})
        if signal and not any(t["ended"] == "rule" for t in shut):
            says.append({"market": name, "title": f"{name}: new {now_says} signal", "text": "Take it or skip it in your trading account."})

        for t in mine:
            if t.get("own") or t["left"] is not None:
                continue
            health, past = _faded(x["health"]), before["told"].get(t["made"])
            if past is None:                                                 # a new trade. If the momentum had already gone, you saw that when you took it
                known = x["gone"] is None or x["gone"].tz_localize("UTC") + paper.SETTLED <= paper.utc(t["made"])
                past = {"said": health if known or first else "", "well": None}
            well = None if health else past["well"] or today
            said = "" if well and (pd.Timestamp(today) - pd.Timestamp(well)).days >= SETTLE else past["said"]
            if RANK[health] > RANK[said]:
                says.append(_momentum(name, "buy" if t["side"] > 0 else "sell", health))
                said = health
            told[t["made"]] = {"said": said, "well": well}
        seen[name] = _day(market.daily.index[-1])
    for made, past in before["told"].items():                                # a market whose prices didn't load today
        if made not in told and any(o["made"] == made and o["market"] not in markets for o in account["orders"]):
            told[made] = past
    if first:
        look = [m for m, _ in paper.fading({n: paper.reading(n, m, account) for n, m in markets.items()}, account, r)]
        says = [{"market": look[0] if len(look) == 1 else None, "title": "Phone alerts are working",
                 "text": f"Worth another look, because the momentum has gone: {', '.join(look)}." if look else "Nothing needs a look today. You'll only hear from me when something changes."}]
    return says, {"opened": account["opened"], "seen": seen, "told": told}


def message(says: list[dict]) -> tuple[str, str]:
    """One message a day at most, however much has changed."""
    if len(says) == 1:
        return says[0]["title"], says[0]["text"]
    return f"{len(says)} changes in your trading account", "\n".join(f"• {s['title']}. {s['text']}" for s in says)
