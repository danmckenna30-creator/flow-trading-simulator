"""The lab: change the settings of any idea and see how it would have done, and where it falls short.

Every idea turns its settings into a list of trades, and everything else is shared. Only years we've already looked at
are used. The rest stay sealed, because they're the only fair test left.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import erf, sqrt

import numpy as np
import pandas as pd

from . import auctions, backtest, crowd, fund_match, gilts, level_test, momentum, trend

RANDOM = 300            # random versions to compare with
FEWEST = 20             # trades needed before saying anything
COSTS = {"None": 0.0, "Normal": 1.0, "Double": 2.0}


@dataclass
class Result:
    """trades has a date index, and the profit before costs and the cost of each trade. random is averages from random versions, before costs."""
    trades: pd.DataFrame
    random: np.ndarray


@dataclass
class Setting:
    label: str
    options: list
    best: object            # what our best version used
    show: dict = field(default_factory=dict)       # nicer names for the options


@dataclass
class Idea:
    question: str
    settings: dict[str, Setting]
    tried: int              # versions already tried, by us and by a scan of every setting on 24 December 2026
    unit: str
    trade: str              # what one trade is
    sealed: str
    note: str


# ── Judging ────────────────────────────────────────────────────────────────

def net(trades: pd.DataFrame, costs: float = 1.0) -> pd.Series:
    return trades["gross"] - costs * trades["cost"]


def chance_of_luck(profit: pd.Series) -> float:
    """The chance that a version with no real edge would do this well. Adds up whole quarters first, as nearby trades aren't separate evidence."""
    by = profit.groupby(profit.index.to_period("Q")).sum()
    if len(by) < 4 or by.std() == 0:
        return 1.0
    return 0.5 * (1 - erf(by.mean() / (by.std(ddof=1) / sqrt(len(by))) / sqrt(2)))


def needed(tries: int) -> float:
    """How small the chance of luck has to be, so that the best of this many tries is only a fluke 1 time in 20."""
    return 1 - 0.95 ** (1 / max(tries, 1))


def judge(result: Result, tries: int, costs: float = 1.0) -> dict:
    trades = result.trades.sort_index()
    profit = net(trades, costs)
    by_year = profit.groupby(profit.index.year).sum()
    best_year = int(by_year.idxmax()) if len(by_year) else None
    lately = profit.iloc[-max(len(profit) // 3, 1):]
    total = profit.cumsum()
    return {"trades": len(profit), "average": float(profit.mean()), "gross": float(trades["gross"].mean()), "won": float((profit > 0).mean()),
            "luck": chance_of_luck(profit), "needed": needed(tries), "tries": tries, "total": total, "by_year": by_year, "best_year": best_year,
            "without_best": float(profit[profit.index.year != best_year].mean()) if len(by_year) > 1 else np.nan,
            "lately": float(lately.mean()), "since": lately.index[0], "worst_fall": float((total - total.cummax().clip(lower=0)).min()),
            "beats": float((trades["gross"].mean() > result.random).mean())}


def checks(j: dict, unit: str) -> list[dict]:
    """Where it falls short: each thing a good idea should do, and whether this one does."""
    show = lambda x: f"{x:+.2f}{unit}"
    cost = j["gross"] - j["average"]
    luck = lambda p: "under 0.1%" if p < 0.001 else f"{p:.1%}"
    return [
        {"check": "Right before costs", "ok": j["gross"] > 0, "why": f"{show(j['gross'])} a trade before costs"},
        {"check": "Still makes money after costs", "ok": j["average"] > 0, "why": f"Costs take {cost:.2f}{unit}, leaving {show(j['average'])}"},
        {"check": "Beats random picks", "ok": j["beats"] >= 0.95, "why": f"Better than {j['beats']:.0%} of random versions. It needs 95%"},
        {"check": "More than luck", "ok": j["luck"] < j["needed"],
         "why": f"Chance it's luck: {luck(j['luck'])}. After {j['tries']} version{'s' if j['tries'] > 1 else ''} tried, it needs to be under {100 * j['needed']:.2g}%"},
        {"check": "Not down to one good year", "ok": j["without_best"] > 0, "why": f"{show(j['without_best'])} a trade without {j['best_year']}"},
        {"check": "Still working lately", "ok": j["lately"] > 0, "why": f"{show(j['lately'])} a trade since {j['since']:%B %Y}, the last third"}]


def passed(found: list[dict]) -> bool:
    return all(c["ok"] for c in found)


# ── The five ideas ─────────────────────────────────────────────────────────

BUY, SELL = "Sell before the auction", "Buy after the auction"
AGAINST, FOLLOW = "Bet against it", "Follow it"
WITH_FUNDS, AGAINST_FUNDS = "Go the funds' way", "Bet against them"
BOND_YEARS = {"2Y": 2, "5Y": 5, "10Y": 10, "30Y": 30}
SLOPE = {"2Y": ("2Y", "5Y"), "5Y": ("2Y", "5Y"), "10Y": ("5Y", "10Y"), "30Y": ("10Y", "30Y")}       # where each bond sits on the curve
BOTH = "Both"

IDEAS = {
    "Trend": Idea(
        "Filter out the noise in 10-year gilts, then buy when yields have been falling and sell when they've been rising.",
        {"lookback": Setting("Look back, days", [20, 50, 100, 150, 200, 250], trend.LOOKBACK),
         "way": Setting("When it's noisy", [trend.NORMAL, trend.SMALLER, trend.SIT_OUT], trend.NORMAL)},
        21, "%", "month", "Nothing. Every year of gilt data has been used.", "Each trade here is one month of following the rule."),
    "Levels": Idea(
        "Work out when trend funds have to switch sides in commodities, and trade straight after they do.",
        {"share": Setting("Money that has to switch", [0.1, 0.2, 0.3, 0.4, 0.5], level_test.BIG, {x: f"{x:.0%} or more" for x in (.1, .2, .3, .4, .5)}),
         "ahead": Setting("Hold for, days", [1, 3, 5, 10, 21], level_test.AHEAD),
         "side": Setting("Trade", [WITH_FUNDS, AGAINST_FUNDS], WITH_FUNDS)},
        53, "%", "switch", "2020 onwards.", "All 13 commodities together."),
    "Auctions": Idea(
        "Governments sell bonds on known dates. Do prices dip before and bounce after?",
        {"bond": Setting("US bond", list(BOND_YEARS), "10Y", {k: f"{v}-year" for k, v in BOND_YEARS.items()}),
         "side": Setting("Trade", [BUY, SELL], BUY),
         "days": Setting("Hold for, days", [1, 2, 3, 5, 7, 10], 5)},
        51, "bp", "auction", "US auctions from November 2026. The live tracker covers those.", "Only 10-year auctions were tested properly."),
    "Momentum": Idea(
        "Score each commodity's month from 0 (good reason) to 100 (people chasing), then trade the next month.",
        {"side": Setting("When it's chasing", [AGAINST, FOLLOW], FOLLOW),
         "score": Setting("Score at least", [50, 55, 60, 65, 70, 75], momentum.CHASING),
         "size": Setting("Move at least", [0.0, 0.5, 1.0, 1.5], momentum.BIG, {0.0: "Any size", 0.5: "Half a normal month", 1.0: "A normal month",
                                                                                1.5: "1.5 normal months"}),
         "part": Setting("Score uses", ["All three", *momentum.PARTS.values()], "All three")},
        195, "%", "bet", "2015 onwards.", "All 13 commodities together."),
    "Crowd": Idea(
        "When small investors pile into a US share with no news, ride it and try to get off in time.",
        {"window": Setting("Wait for, days", crowd.WINDOWS, 21),
         "climb": Setting("Climb", crowd.CLIMBS, 0.0, {0.0: "Any size", 1.0: "At least a normal move"}),
         "crowd": Setting("Crowd", crowd.CROWDS, 3.0, {x: f"{x:g} times usual" for x in crowd.CROWDS}),
         "way": Setting("Get off", [*crowd.WAYS, crowd.NEVER, crowd.NOW], crowd.IN_OUT),
         "size": Setting("Companies", [BOTH, "big", "smaller"], BOTH, {"big": "Big", "smaller": "Smaller"})},
        365, "%", "ride", "2020 onwards.", "Compared with similar shares."),
}


def pick_random(groups: list[tuple[np.ndarray, int]], seed: int = 1) -> np.ndarray:
    """The average of many random versions. Each group is (every result it could have had, how many to pick)."""
    rng, total, count = np.random.default_rng(seed), np.zeros(RANDOM), 0
    for values, n in groups:
        if n and len(values):
            total += rng.choice(values, (RANDOM, n)).sum(axis=1)
            count += n
    return total / max(count, 1)


def table(dates, gross, cost) -> pd.DataFrame:
    return pd.DataFrame({"gross": np.asarray(gross, float), "cost": np.asarray(cost, float)}, pd.DatetimeIndex(dates)).dropna().sort_index()


def run_trend(data: dict, lookback: int, way: str) -> Result:
    history, sonia = data["gilts"], data["sonia"]
    wanted = trend.positions(history["10Y"], lookback)[way]
    profit = gilts.daily_profit(history, sonia)["total"].loc[wanted.index[0]:]
    day = backtest.run(wanted, profit, gilts.value_of_a_bp(history["10Y"]))
    month = day.groupby(day.index.to_period("M"))[["gross", "cost"]].sum()
    held, made, rng = day["held"].to_numpy(), profit.reindex(day.index).to_numpy(), np.random.default_rng(1)
    rolls = rng.integers(250, len(held) - 250, RANDOM)                         # the same trades, at the wrong times
    return Result(table(month.index.to_timestamp(how="end").normalize(), month["gross"], month["cost"]),
                  np.array([(np.roll(held, k) * made).sum() for k in rolls]) / len(month))


def run_levels(data: dict, share: float, ahead: int, side: str) -> Result:
    sign, parts, groups = 1 if side == WITH_FUNDS else -1, [], []
    for price in data["commodities"].values():
        day = level_test.days_that_matter(price[:level_test.MOCK_END], data["mix"], ahead=ahead).iloc[:-1]
        hit = day[day["money"].abs() >= share]
        parts.append(table(hit.index, sign * np.sign(hit["money"]) * hit["percent"], 2 * momentum.COST))
        flips = np.random.default_rng(len(groups)).choice([-1, 1], len(day))
        groups.append((day["percent"].to_numpy() * flips, len(hit)))
    return Result(pd.concat(parts).sort_index(), pick_random(groups))


def run_auctions(data: dict, bond: str, side: str, days: int) -> Result:
    curve = data["treasuries"][:auctions.LAST].dropna(subset=[bond, *SLOPE[bond]])
    y, (low, high) = curve[bond], SLOPE[bond]
    slope = (curve[high] - curve[low]) / (BOND_YEARS[high] - BOND_YEARS[low])               # % for each year of length
    funds = data["fed_funds"].reindex(y.index, method="ffill")
    per_bp = pd.Series(gilts.bond_price(y - 0.005, y, BOND_YEARS[bond]) - gilts.bond_price(y + 0.005, y, BOND_YEARS[bond]), y.index)
    nights = y.index.to_series().diff().dt.days
    before = y.shift(1)
    price = pd.Series(gilts.bond_price(y, before, BOND_YEARS[bond]) - 100, y.index)
    pays = (y + slope * per_bp * 100 - funds).shift(1) * nights / 365                       # what holding it pays, after borrowing
    short = -(price + pays).rolling(days).sum() / per_bp.shift(days)                        # sold `days` ago, bought back today
    every = short if side == BUY else -short.shift(-days)                                   # or bought today and sold `days` later
    every = every.dropna()
    sold = data["auctions"][bond]
    sold = sold[sold.isin(every.index)]
    near = auctions.fake_choices(every.index, sold)
    return Result(table(sold, every[sold], 2 * backtest.COST_BP), pick_random([(every.to_numpy()[c], 1) for c in near]))


def run_momentum(data: dict, side: str, score: int, size: float, part: str) -> Result:
    t = data["months"]
    names = {v: f"{k}_rank" for k, v in momentum.PARTS.items()}
    marks = t["score"] if part == "All three" else t[names[part]]
    big, sign = t[(t["size"] >= size) & t["score"].notna()], 1 if side == FOLLOW else -1
    hit = big[(marks[(t["size"] >= size) & t["score"].notna()] >= score).to_numpy()]
    made = lambda x: (sign * x["side"] * x["next"]).to_numpy()
    groups = [(made(g), int((hit["market"] == m).sum())) for m, g in big.groupby("market")]
    return Result(table(hit.index, made(hit), 2 * momentum.COST), pick_random(groups))


def run_crowd(data: dict, window: int, climb: float, crowd_size: float, way: str, size: str) -> Result:
    t = data["rides"]
    keep = lambda x: x if size == BOTH else x[x["size"] == size]
    hit = keep(t[(t["window"] == window) & (t["climb"] == climb) & (t["crowd"] == crowd_size)])
    pool = keep(t[t["window"] == 0])

    def cost(x):
        borrow = x["size"].astype(str).map(crowd.BORROW).astype(float) * crowd.AGAINST_DAYS / 252 if way == crowd.NOW else 0
        return (2 * x["size"].astype(str).map(crowd.COST).astype(float) + borrow) * 100

    key = lambda x: [x["start"].dt.to_period("Q").astype(str), x["size"].astype(str)]
    before = pool[way].astype(float) + cost(pool)
    counts, groups = hit.groupby(key(hit)).size(), []
    for k, rows in before.groupby(key(pool)):
        groups.append((rows.to_numpy(), int(counts.get(k, 0))))
    return Result(table(hit["start"], hit[way].astype(float) + cost(hit), cost(hit)), pick_random(groups))


def run(name: str, data: dict, settings: dict) -> Result:
    how = dict(settings)
    if name == "Crowd":
        how["crowd_size"] = how.pop("crowd")
    return {"Trend": run_trend, "Levels": run_levels, "Auctions": run_auctions, "Momentum": run_momentum, "Crowd": run_crowd}[name](data, **how)


def mix_of_funds(positions: pd.DataFrame) -> pd.Series:
    return fund_match.find_mix(positions[positions["date"] <= fund_match.FIT_END])


def scored_months(history: dict, dates: pd.DataFrame) -> pd.DataFrame:
    """Every commodity month up to the end of 2014, scored. Later ones are cut off before anything is worked out."""
    end = momentum.BUILD_END
    return momentum.stretch(pd.concat([momentum.months(p[:end], h[:end], m, dates) for m, (p, h) in history.items()]).sort_index(), "build")
