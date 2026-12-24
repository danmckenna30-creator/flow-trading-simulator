"""Momentum calculator: is there a good reason for this move, or are people chasing?

Every month, each commodity's last month of price moves gets a score. 0 means it came with news,
big funds got in first and it isn't crowded. 100 means the opposite. The rules are in NOTES.md and
were written before any of this was run.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .fund_match import sides
from .periods import Locked

BUILD_END, MOCK_END = pd.Timestamp("2014-12-31"), pd.Timestamp("2019-12-31")
MONTH, NOISE_DAYS = 21, 60          # trading days
JUMP = 2.0                          # standard deviations
YEAR, LEAD = 52, 4                  # weeks
OUT_AFTER = 6                       # days from the Tuesday a report describes until we can use it
ENOUGH = 24                         # earlier months needed before a month can be scored
BIG = 0.5                           # of a normal month
CHASING, REASON = 60, 40
COST = 0.05                         # % each way
PARTS = {"quiet": "No news", "nobody": "Nobody first", "crowded": "Crowded"}

# The CFTC's code and Yahoo's ticker for each market.
MARKETS = {"Gold": ("088691", "GC=F"), "Silver": ("084691", "SI=F"), "Platinum": ("076651", "PL=F"), "Copper": ("085692", "HG=F"),
           "WTI crude": ("067651", "CL=F"), "Natural gas": ("023651", "NG=F"), "Corn": ("002602", "ZC=F"), "Wheat": ("001602", "ZW=F"),
           "Soybeans": ("005602", "ZS=F"), "Sugar": ("080732", "SB=F"), "Coffee": ("083731", "KC=F"), "Cotton": ("033661", "CT=F"),
           "Live cattle": ("057642", "LE=F")}


# ── News ───────────────────────────────────────────────────────────────────

def news_days(days: pd.DatetimeIndex, market: str, dates: pd.DataFrame) -> np.ndarray:
    """True on every trading day with scheduled news for this market."""
    def on(when, later=0):
        spots = days.searchsorted(pd.DatetimeIndex(when)) + later       # a holiday moves it to the next trading day
        return spots[(spots >= later) & (spots < len(days))]

    hit = np.zeros(len(days), bool)
    known = dates[dates["date"].between(days[0], days[-1])]
    hit[on(known["date"])] = True
    hit[on(known.loc[known["news"] == "Fed", "date"], 1)] = True
    week = pd.Series(range(len(days)), days).groupby(days.to_period("W"))
    if market == "WTI crude":           # Wednesday, or Thursday after a holiday
        hit[week.nth(2).to_numpy()] = True
    if market == "Natural gas":         # Thursday, or the day before if that's a holiday
        by_thursday = pd.Series(range(len(days)), days)[days.day_of_week <= 3]
        hit[by_thursday.groupby(by_thursday.index.to_period("W")).last().to_numpy()] = True
    return hit


def jumps(returns: pd.Series) -> pd.Series:
    """Days that moved far more than usual, so something probably happened. Usual is days 60 to 11 before."""
    return returns.abs() > JUMP * returns.rolling(50).std().shift(11)


# ── The three parts ────────────────────────────────────────────────────────

def price_parts(prices: pd.Series, market: str, dates: pd.DataFrame) -> pd.DataFrame:
    """For every day: the last month's move, how big that is, and how much of it came without news."""
    prices = prices[prices > 0].dropna()
    r = np.log(prices).diff()
    news = news_days(prices.index, market, dates) | jumps(r).to_numpy()
    move, on_news = r.rolling(MONTH).sum(), r.where(news, 0.0).rolling(MONTH).sum()
    rest, side = move - on_news, np.sign(move)
    normal = r.rolling(NOISE_DAYS).std().shift(MONTH) * np.sqrt(MONTH)
    return pd.DataFrame({"side": side, "move": move * 100, "normal": normal * 100, "size": move.abs() / normal,
                         "quiet": side * rest / (rest.abs() + on_news.abs())})


def fund_parts(prices: pd.Series, held: pd.Series) -> pd.DataFrame:
    """For every weekly report: how crowded funds are, and how much they bought on their own in the last four weeks."""
    trend = sides(prices).mean(axis=1).reindex(held.index, method="ffill", tolerance=pd.Timedelta(days=5))
    bought, expected = held.diff(LEAD), trend.diff(LEAD)
    pair = (bought * expected).where(bought.notna() & expected.notna())
    slope = pair.expanding(YEAR).sum() / (expected ** 2).where(pair.notna()).expanding(YEAR).sum()        # past reports only
    return pd.DataFrame({"own": bought - slope * expected, "extra": held - held.rolling(YEAR).mean().shift(1)})


def parts(prices: pd.Series, held: pd.Series, market: str, dates: pd.DataFrame) -> pd.DataFrame:
    """The three parts for every trading day, each measured in the direction of the move. Higher means more like chasing."""
    table, funds = price_parts(prices, market, dates), fund_parts(prices, held.sort_index())
    days = table.index

    def known(column, by):
        """The newest report dated on or before each of these days."""
        spots = funds.index.searchsorted(by, side="right") - 1
        return np.where(spots >= 0, funds[column].to_numpy()[np.maximum(spots, 0)], np.nan)

    began = pd.Series(days, days).shift(MONTH)
    usable = began.notna().to_numpy()
    own = np.full(len(days), np.nan)
    own[usable] = known("own", pd.DatetimeIndex(began[usable]))
    table["nobody"] = -table["side"] * own
    table["crowded"] = table["side"] * known("extra", days - pd.Timedelta(days=OUT_AFTER))
    return table


def rank(now: float, before: np.ndarray) -> float:
    """Where a value sits among earlier ones, from 0 (lowest) to 100 (highest)."""
    before = before[~np.isnan(before)]
    if np.isnan(now) or len(before) < ENOUGH:
        return np.nan
    return 100 * ((before < now).mean() + (before == now).mean() / 2)


def month_ends(days: pd.DatetimeIndex) -> np.ndarray:
    """Positions of the last trading day of each finished month."""
    spots = pd.Series(range(len(days)), days).groupby(days.to_period("M")).last().to_numpy()
    return spots[:-1]


def score(table: pd.DataFrame) -> pd.DataFrame:
    """Scores for a set of months in date order, each ranked only against the months before it."""
    out = pd.DataFrame({k: [rank(v, table[k].to_numpy()[:i]) for i, v in enumerate(table[k])] for k in PARTS}, table.index)
    out["score"] = out.mean(axis=1, skipna=False)
    return out


def now(prices: pd.Series, held: pd.Series, market: str, dates: pd.DataFrame) -> dict:
    """Today's reading: the last month's move, ranked against every finished month."""
    daily = parts(prices, held, market, dates)
    before, last = daily.iloc[month_ends(daily.index)], daily.iloc[-1]
    ranks = {k: rank(last[k], before[k].to_numpy()) for k in PARTS}
    return {"market": market, "date": daily.index[-1], "move": float(np.expm1(last["move"] / 100) * 100), "big": bool(last["size"] >= BIG),
            **ranks, "score": float(np.mean(list(ranks.values())))}


# ── Betting on it ──────────────────────────────────────────────────────────

def months(prices: pd.Series, held: pd.Series, market: str, dates: pd.DataFrame) -> pd.DataFrame:
    """One row per month: the move, its score, and what the price did next. Not to be looked at past MOCK_END."""
    daily = parts(prices, held, market, dates)
    spots = month_ends(daily.index)
    table = daily.iloc[spots]
    ranks = score(table).rename(columns={k: f"{k}_rank" for k in PARTS})
    price = prices[prices > 0].dropna().to_numpy()
    enter = np.minimum(spots + 1, len(price) - 1)              # the next day's close
    leave = np.append(enter[1:], len(price) - 1)               # until the same point next month
    out = table.join(ranks).assign(market=market, next=(price[leave] / price[enter] - 1) * 100, left=daily.index[leave])
    return out.iloc[:-1]


def stretch(table: pd.DataFrame, name: str, unlock: bool = False) -> pd.DataFrame:
    """One period's months. A month only belongs to it if the trade was over before the period ended."""
    if name == "build":
        return table[table["left"] <= BUILD_END]
    if name == "mock":
        return table[(table.index > BUILD_END) & (table["left"] <= MOCK_END)]
    if name == "final" and unlock:
        return table[table.index > MOCK_END]
    raise Locked("2020 onwards stays locked until the calculator has passed the build and mock years.")


def chance_of_nothing(profit: pd.Series, runs: int = 10_000, seed: int = 1) -> float:
    """How likely it is that the true average is zero or less. Resamples whole months, because markets move together."""
    by = profit.groupby(profit.index.to_period("M")).agg(["sum", "count"]).to_numpy()
    total = by[np.random.default_rng(seed).integers(len(by), size=(runs, len(by)))].sum(axis=1)
    return float((total[:, 0] / total[:, 1] <= 0).mean())


def run(table: pd.DataFrame, name: str, unlock: bool = False, sets: int = 1000, seed: int = 1) -> dict:
    """Bet against every big chasing move, next to betting against big moves picked at random."""
    t = stretch(table, name, unlock)
    big = t[(t["size"] >= BIG) & t["score"].notna()].sort_values("market", kind="stable")
    against = (-big["side"] * big["next"] - 2 * COST) / big["normal"]
    follow = (big["side"] * big["next"] - 2 * COST) / big["normal"]
    chasing, reason = big["score"] >= CHASING, big["score"] <= REASON

    rng, fakes = np.random.default_rng(seed), np.zeros(sets)
    for _, spots in big.groupby("market").indices.items():     # the same number of bets in each market
        count = int(chasing.to_numpy()[spots].sum())
        fakes += [against.to_numpy()[rng.choice(spots, count, replace=False)].sum() for _ in range(sets)]
    fakes /= max(chasing.sum(), 1)
    percent = -big["side"] * big["next"] - 2 * COST
    bets = against[chasing]
    return {"months": len(t), "big": len(big), "bets": int(chasing.sum()), "from": str(t.index.min().date()), "to": str(t["left"].max().date()),
            "profit": float(bets.mean()), "give": float(2 * bets.std() / np.sqrt(len(bets))), "percent": float(percent[chasing].mean()),
            "won": float((bets > 0).mean()), "beats": float((bets.mean() > fakes).mean()), "fake": float(fakes.mean()),
            "chance_of_nothing": chance_of_nothing(bets),
            "others": {"Follow chasing moves": float(follow[chasing].mean()), "Follow good-reason moves": float(follow[reason].mean()),
                       "Bet against good-reason moves": float(against[reason].mean()), "Bet against every big move": float(against.mean())},
            "reasons": int(reason.sum())}


def passed(result: dict) -> bool:
    return bool(result["beats"] >= 0.95 and result["chance_of_nothing"] < 0.05)
