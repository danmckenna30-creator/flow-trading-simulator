"""Simple momentum: buy once a rise is big enough, sell once a fall is. And the game where you can say no.

The rules are in NOTES.md, section 9, and were written before any of this was run.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LOOKBACK = 252         # trading days, about a year
LINE = 0.5             # of a normal move over that long
MONTH, NOISE_DAYS = 21, 60
QUICK = 63             # trading days, about three months
WORTH = 1000           # pounds: what a normal month's move makes or loses
COST = 0.0005          # each way
TRY_LOOKBACKS, TRY_LINES = [21, 63, 126, 252], [0.25, 0.5, 1.0]
BEFORE = 250           # days the game shows before a signal


# ── The rule ───────────────────────────────────────────────────────────────

def momentum(price: pd.Series, lookback: int = LOOKBACK) -> pd.Series:
    """The move over the lookback, in %."""
    return (price / price.shift(lookback) - 1) * 100


def strength(price: pd.Series, lookback: int = LOOKBACK) -> pd.Series:
    """The same move as a share of a normal one, so 1 means a normal move whatever the market."""
    r = np.log(price).diff()
    return r.rolling(lookback).sum() / (r.rolling(lookback).std() * np.sqrt(lookback))


def side(price: pd.Series, lookback: int = LOOKBACK, line: float = LINE) -> pd.Series:
    """+1 bought, -1 sold, 0 before the first signal. Decided at each close using nothing after it."""
    return hold(strength(price, lookback), line)


def hold(s: pd.Series, line: float = LINE) -> pd.Series:
    """Which side a strength puts you on: change at the line, and keep what you have in between."""
    call = pd.Series(np.where(s >= line, 1.0, np.where(s <= -line, -1.0, np.nan)), s.index)
    return call.ffill().fillna(0.0)


def normal_month(price: pd.Series) -> np.ndarray:
    """A normal month's move, as a share of the price, from the last 60 days."""
    return (price.pct_change().rolling(NOISE_DAYS).std() * np.sqrt(MONTH)).to_numpy()


def make(price: np.ndarray, way: float, size: float, enter: int, leave: int) -> float:
    """Pounds made between two closes, after costs. size is the pounds traded."""
    end = price[leave] / price[enter]
    return size * (way * (end - 1) - COST * (1 + end))


def trades(price: pd.Series, sides: np.ndarray) -> list[dict]:
    """Every trade: seen at one close, done at the next, and held until the rule changes its mind.

    The last one is closed at the final price, because we can't see past it.
    """
    p, usual = price.to_numpy(), normal_month(price)
    changes = np.flatnonzero(np.diff(sides, prepend=0.0))
    out = []
    for n, seen in enumerate(changes):
        enter = seen + 1
        last = n + 1 == len(changes)
        leave = len(p) - 1 if last else min(changes[n + 1] + 1, len(p) - 1)
        if sides[seen] == 0 or enter >= leave or not usual[seen] > 0:
            continue
        size = WORTH / usual[seen]
        out.append({"seen": int(seen), "enter": int(enter), "leave": int(leave), "side": float(sides[seen]), "size": float(size), "cut": last,
                    "made": float(make(p, sides[seen], size, enter, leave))})
    return out


def past(price: pd.Series, line: float = LINE) -> list[dict]:
    """Every signal and how the price moved in its favour, in %, from the close after it to the close after it changed.

    until is None for the one it's in now. vague means it was already past the line when the prices start.
    """
    sides, p = side(price, line=line).to_numpy(), price.to_numpy()
    first, last = int(np.argmax(strength(price).notna().to_numpy())), len(p) - 1
    changes, out = np.flatnonzero(np.diff(sides, prepend=0.0)), []
    for n, seen in enumerate(changes):
        end = changes[n + 1] if n + 1 < len(changes) else None
        enter, leave = min(seen + 1, last), last if end is None else min(end + 1, last)
        out.append({"side": float(sides[seen]), "since": price.index[seen], "until": None if end is None else price.index[end], "price": float(p[seen]), "vague": bool(seen <= first),
                    "made": float(sides[seen] * (p[leave] / p[enter] - 1) * 100) if leave > enter else None})
    return out


def daily(price: pd.Series, found: list[dict]) -> pd.Series:
    """The same trades as pounds made each day. Adds up to exactly the same total."""
    p, out = price.to_numpy(), np.zeros(len(price))
    for t in found:
        a, b, size = t["enter"], t["leave"], t["size"]
        out[a + 1:b + 1] += t["side"] * size * np.diff(p[a:b + 1]) / p[a]
        out[a] -= size * COST
        out[b] -= size * COST * p[b] / p[a]
    return pd.Series(out, price.index)


# ── The test ───────────────────────────────────────────────────────────────

LATER, EARLIER = LOOKBACK + 1, LOOKBACK + QUICK + 1          # the least a random version is moved by, either way


def fair_shifts(days: int, rng, sets: int | None = None):
    """How many days later to start the pattern, where anything off the end goes back to the beginning.

    Going round the end is the same as moving earlier. Moved up to a year earlier, a trade would be on during the very move that caused it, so it
    would already know what happens. Those are left out. Until 2 January 2027 they weren't, which made random versions look too good.
    """
    return rng.integers(LATER, days - EARLIER + 1, sets)


def shifted(price: pd.Series, sides: np.ndarray, rng) -> float:
    """What the same pattern of buying and selling makes when it's moved to random dates."""
    first = int(np.argmax(sides != 0))
    moved = sides.copy()
    moved[first:] = np.roll(sides[first:], fair_shifts(len(sides) - first, rng))
    return sum(t["made"] for t in trades(price, moved))


def chance_of_nothing(pounds: pd.Series, runs: int = 10_000, seed: int = 1) -> float:
    """How likely it is that there's no real profit. Resamples whole quarters, all markets together."""
    by = pounds.groupby(pounds.index.to_period("Q")).sum().to_numpy()
    return float((by[np.random.default_rng(seed).integers(len(by), size=(runs, len(by)))].sum(axis=1) <= 0).mean())


def run(prices: dict[str, pd.Series], lookback: int = LOOKBACK, line: float = LINE, sets: int = 1000, seed: int = 1, decide=None) -> dict:
    """The rule on every market. prices must already stop where the stretch being tested stops.

    decide gives the side for a price, for a rule that isn't this one.
    """
    rng, found, pounds, fakes, holding = np.random.default_rng(seed), [], [], np.zeros(sets), 0.0
    by_market = {}
    for market, price in prices.items():
        sides = (decide(price) if decide else side(price, lookback, line)).to_numpy()
        t = trades(price, sides)
        found += t
        pounds.append(daily(price, t))
        by_market[market] = sum(x["made"] for x in t)
        if sets and t:
            fakes += [shifted(price, sides, rng) for _ in range(sets)]
        holding += sum(x["made"] for x in trades(price, np.where(sides != 0, 1.0, 0.0)))
    total = pd.concat(pounds, axis=1).fillna(0).sum(axis=1).sort_index()
    made = np.array([t["made"] for t in found])
    years = len(total[total.ne(0).cummax()]) / 252
    month = total.groupby(total.index.to_period("M")).sum()
    out = {"trades": len(made), "won": float((made > 0).mean()), "average": float(made.mean()), "typical": float(np.median(made)), "total": float(made.sum()),
           "best5": float(np.sort(made)[-5:].sum()), "years": years, "ratio": float(month.mean() / month.std() * np.sqrt(12)),
           "fall": float((total.cumsum() - total.cumsum().cummax().clip(lower=0)).min()), "chance_of_nothing": chance_of_nothing(total),
           "holding": holding, "markets": by_market, "to": str(max(p.index[-1] for p in prices.values()).date())}
    if sets:
        out |= {"beats": float((made.sum() > fakes).mean()), "fake": float(np.median(fakes)), "fake_high": float(np.percentile(fakes, 95))}
    return out


def passed(result: dict) -> bool:
    return bool(result["total"] > 0 and result["beats"] >= 0.95 and result["chance_of_nothing"] < 0.05)


# ── Is it running out of steam? ─────────────────────────────────────────────

CUT = 0.0              # out of steam once the pace is down to this share of the usual one
BUILDING, SLOWING, OUT = "Building", "Slowing", "Out of steam"


def reading(now: float, usual: float, cut: float = CUT) -> str:
    """Both are the pace in the trade's direction. cut is the share of the usual pace that counts as out of steam."""
    now, usual = round(now, 6), round(usual, 6)          # so a tie counts as a tie
    return OUT if now <= cut * max(usual, 0) else BUILDING if now >= usual else SLOWING


GONE, FLIPPED = "Gone", "Flipped"              # the year has turned against the trade, and then the last three months as well


def health(now: float, usual: float, cut: float = CUT) -> str:
    """The recheck on a live signal. Like reading, but once the year itself is against the trade, a better last three months can't make it look strong.
    reading stays as it is, because the practice game and its test use it."""
    return reading(now, usual, cut) if not round(usual, 6) <= 0 else FLIPPED if round(now, 6) <= 0 else GONE


def against(price: pd.Series, way: float) -> np.ndarray:
    """For every close, whether the last year is flat or against a trade on this side."""
    return np.round(way * momentum(price).to_numpy(), 6) <= 0


def paces(price: np.ndarray, year: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The average move a month, in %, over the last three months and the last year. year is the move over a year, in %."""
    quick = np.full(len(price), np.nan)
    quick[QUICK:] = np.log(price[QUICK:] / price[:-QUICK]) * 100 * MONTH / QUICK
    return quick, np.log1p(year / 100) * 100 * MONTH / LOOKBACK


def case_steam(case: dict, cut: float = CUT) -> dict:
    """The readings for every day of a past signal, using nothing after each day."""
    now, usual = paces(np.array(case["price"], float), np.array(case["momentum"], float))
    known = lambda x: [None if np.isnan(v) else round(float(v), 2) for v in x]
    state = [None if np.isnan(a) or np.isnan(b) else reading(case["side"] * a, case["side"] * b, cut) for a, b in zip(now, usual)]
    return {"pace": known(now), "usual": known(usual), "state": state}


def ran_out(case: dict, cut: float = CUT) -> int | None:
    """The first day in the trade with no steam left, if there's still time to act on it before the rule gets out."""
    state = case_steam(case, cut)["state"]
    return next((d for d in range(case["enter"], case["leave"] - 1) if state[d] == OUT), None)


def signals(prices: dict[str, pd.Series], line: float = LINE) -> list[dict]:
    """Every past signal for the game, with the prices around it. The day of the signal is 100."""
    out = []
    for market, price in prices.items():
        sides, s, year = side(price, line=line).to_numpy(), strength(price), momentum(price).to_numpy()
        first = int(np.argmax(s.notna().to_numpy()))
        for t in trades(price, sides):
            if t["seen"] <= first:                 # already past the line on the first day, so nobody saw it cross
                continue
            start = max(t["seen"] - BEFORE, 0)
            cut = slice(start, t["leave"] + 1)
            known = lambda x, digits: [None if np.isnan(v) else round(float(v), digits) for v in x[cut]]
            c = {"market": market, "day": str(price.index[t["seen"]].date()), "end": str(price.index[t["leave"]].date()), "cut": t["cut"], "side": t["side"],
                 "size": round(t["size"], 2), "price": known(price.to_numpy() / price.iloc[t["seen"]] * 100, 3),
                 "momentum": known(year, 1), "strength": known(s.to_numpy(), 3)}
            c |= {k: t[k] - start for k in ("seen", "enter", "leave")}
            c["rule"] = round(yours(c, True, None), 2)
            out.append(c)
    return [out[k] for k in np.random.default_rng(25).permutation(len(out))]         # a random order, the same every time


LINES = [round(0.1 + 0.05 * k, 2) for k in range(29)]             # what the sliders can be set to
CUTS = [round(-0.5 + 0.05 * k, 2) for k in range(26)]
SEEN = {(0.25, CUT), (LINE, CUT), (1.0, CUT)}                     # Dan saw how these did on the test tab before there were sliders


PROFITS = [0, 250, 500, 750, 1000, 1500, 2000, 3000, 4000, 5000, 7500, 10000]          # 0 is off


def what_if(cases: list[dict], cut: float, target: float = 0) -> dict:
    """What some settings would have done in the game's years: following the rule, getting out when the steam runs out, and
    getting out at a profit target or when the steam runs out, whichever is first."""
    first = lambda *days: min((d for d in days if d is not None), default=None)
    profit = np.array([yours(c, True, first(ran_out(c, cut), hit_profit(c, target))) for c in cases])
    steam = np.array([yours(c, True, ran_out(c, cut)) for c in cases])
    rule = np.array([c["rule"] for c in cases])
    return {"signals": len(cases), "rule": float(rule.sum()), "won": float((rule > 0).mean()), "steam": float(steam.sum()), "steam_won": float((steam > 0).mean()),
            "profit": float(profit.sum()), "profit_won": float((profit > 0).mean())}


def needed(tries: int) -> float:
    """How many random versions a setting has to beat. It goes up with every setting tried, because one will look good by luck."""
    return 1 - 0.05 / max(tries, 1)


def hit_profit(case: dict, target: float) -> int | None:
    """The first day you're up by the target, if there's still time to act on it before the rule gets out."""
    if not target:
        return None
    end = np.array(case["price"][case["enter"]:case["leave"]]) / case["price"][case["enter"]]
    up = np.flatnonzero(case["size"] * (case["side"] * (end - 1) - COST * (1 + end)) >= target)
    return case["enter"] + int(up[0]) if len(up) else None


def steam_test(cases: list[dict], runs: int = 5000, seed: int = 1) -> dict:
    """Getting out when the steam runs out, next to the rule, and next to getting out just as early on the wrong trades."""
    outs = [ran_out(c) for c in cases]
    rule, steam = (np.array([yours(c, True, o) for c, o in zip(cases, x)]) for x in ([None] * len(cases), outs))
    held = np.array([(exit_day(c, o) - c["enter"]) / (c["leave"] - c["enter"]) for c, o in zip(cases, outs)])
    paths = [np.array([yours(c, True, d - 1) for d in range(c["enter"] + 1, c["leave"] + 1)]) for c in cases]      # what each exit day would make
    rng, fakes = np.random.default_rng(seed), np.zeros(runs)
    for k in range(runs):
        fakes[k] = sum(p[max(round(h * len(p)), 1) - 1] for p, h in zip(paths, rng.permutation(held)))
    return {"trades": len(cases), "early": sum(o is not None for o in outs), "rule": float(rule.sum()), "steam": float(steam.sum()),
            "won": float((steam > 0).mean()), "rule_won": float((rule > 0).mean()), "better": float((steam > rule + .5).sum() / max(sum(o is not None for o in outs), 1)),
            "worst": float(np.min(steam)), "rule_worst": float(np.min(rule)), "best5": float(np.sort(steam)[-5:].sum()), "rule_best5": float(np.sort(rule)[-5:].sum()),
            "beats": float((steam.sum() > fakes).mean()), "fake": float(np.median(fakes))}


def helped(case: int, total: int, seed: int = 26) -> bool:
    """Whether this practice signal shows the steam reading. A fixed random half do."""
    return bool(np.random.default_rng(seed).permutation(total)[case] < total // 2)


def exits(calls: list[dict], runs: int = 5000, seed: int = 1) -> dict | None:
    """What getting out early added to each trade you took, with and without the steam reading. Needs at least one of each."""
    t = pd.DataFrame([c for c in calls if c["took"] and c["helper"] is not None])
    if not len(t) or t["helper"].nunique() < 2:
        return None
    gap, shown = (t["you"] - t["rule"]).to_numpy(), t["helper"].to_numpy(bool)
    diff = lambda s: gap[s].mean() - gap[~s].mean()
    rng = np.random.default_rng(seed)
    return {"with": float(gap[shown].mean()), "without": float(gap[~shown].mean()), "n_with": int(shown.sum()), "n_without": int((~shown).sum()),
            "beats": float(np.mean([diff(shown) > diff(rng.permutation(shown)) for _ in range(runs)]))}


# ── You against the rule ───────────────────────────────────────────────────

def exit_day(case: dict, out: int | None) -> int:
    """The close you get out at: the one after you pressed the button, and never later than the rule."""
    return case["leave"] if out is None else min(max(out + 1, case["enter"] + 1), case["leave"])


def halves(case: dict, out: int | None, half: int) -> tuple[float, float]:
    """Pounds made by the half you sold on the way, and by the half you kept."""
    first = half if out is None else min(half, out)
    return yours(case, True, first) / 2, yours(case, True, out) / 2


def yours(case: dict, took: bool, out: int | None, half: int | None = None) -> float:
    """Pounds your version of a trade made. out is the day you pressed get out, or None if you left it to the rule.

    half is the day you pressed sell half, if you did.
    """
    if not took:
        return 0.0
    if half is not None:
        return sum(halves(case, out, half))
    return make(np.array(case["price"]), case["side"], case["size"], case["enter"], exit_day(case, out))


def scores(calls: list[dict], runs: int = 5000, seed: int = 1) -> dict:
    """calls each have rule (what the rule made), you (what you made) and took."""
    t = pd.DataFrame(calls)
    took = t["took"].astype(bool)
    n, rule = int(took.sum()), t["rule"].to_numpy()
    out = {"shown": len(t), "took": n, "you": float(t["you"].sum()), "rule": float(rule.sum()), "exits": float((t["you"] - t["rule"])[took].sum()),
           "taken": float(t["rule"][took].mean()) if n else None, "skipped": float(t["rule"][~took].mean()) if n < len(t) else None,
           "running": t[["you", "rule"]].cumsum(), "beats": None}
    if 0 < n < len(t):       # the same number of picks, made at random
        rng = np.random.default_rng(seed)
        random = np.array([rule[rng.permutation(len(t))[:n]].sum() for _ in range(runs)])
        out["beats"] = float((rule[took].sum() > random).mean())
    return out


# ── Right now ──────────────────────────────────────────────────────────────

def now(price: pd.Series, market: str, line: float = LINE, cut: float = CUT) -> dict:
    """Today's reading, and the last time the rule changed its mind."""
    price = price[price > 0].dropna()
    sides = side(price, line=line)
    changes, way = np.flatnonzero(np.diff(sides.to_numpy(), prepend=0.0)), float(sides.iloc[-1])
    seen = int(changes[-1]) if len(changes) else 0           # a new share might never have had a signal, and then side is 0
    quick, usual = paces(price.to_numpy(), momentum(price).to_numpy())
    bad = against(price, way) if way else np.zeros(len(price), bool)
    since = price.index[len(bad) - int(np.argmin(bad[::-1]))] if bad[-1] and not bad.all() else None
    return {"market": market, "health": health(way * quick[-1], way * usual[-1], cut), "gone": since, "date": price.index[-1], "momentum": float(momentum(price).iloc[-1]), "strength": float(strength(price).iloc[-1]),
            "side": way, "since": price.index[seen], "age": len(price) - 1 - seen,
            "pace": float(quick[-1]), "usual": float(usual[-1]), "steam": reading(way * quick[-1], way * usual[-1], cut)}
