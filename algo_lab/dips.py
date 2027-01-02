"""Dips with the trend: buy a strong share that's just fallen behind its sector with no news, and sell a weak one that's jumped ahead.

The rules are in NOTES.md, section 16, and were written before any of this was run. Every table has days down and companies across.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import crowd, limit, simple, stage, steady

FIRST_START, FIRST_END, LOCKED_END = pd.Timestamp("2010-07-01"), pd.Timestamp("2019-12-31"), pd.Timestamp("2026-12-31")
WEEK = 5
GAP = 1.5              # normal weeks behind or ahead of the sector
MOST = 30              # trades a week before they're all scaled down
SECTOR_COST = 0.0002   # each way
JOINED, PLAIN = "Dips with the trend", "Plain mean reversion"


def clean_open(opens: pd.DataFrame, close: pd.DataFrame) -> pd.DataFrame:
    """Opens over 10% away from both the close before and that day's close, on the same side, are bad prices. The close is used instead."""
    before = close.ffill().shift(1)
    bad = ((opens > 1.1 * before) & (opens > 1.1 * close)) | ((opens < before / 1.1) & (opens < close / 1.1)) | ~(opens > 0)
    return opens.where(~bad, close)


def weeks(days: pd.DatetimeIndex) -> np.ndarray:
    """Where each week's last close is. The newest week isn't counted, because it needs a week after it."""
    week = days.to_period("W")
    return np.flatnonzero(np.append(week[1:] != week[:-1], False))


def readings(t: dict) -> dict[str, pd.DataFrame]:
    """What's known about every company at every close."""
    close, allowed, filed = t["close"], t["allowed"], t["filed"]
    r = np.log(close).diff()
    gap = r - crowd.similar(r, t["sector"], allowed)
    usual = gap.rolling(simple.NOISE_DAYS, min_periods=simple.NOISE_DAYS - 5).std()
    before = usual.shift(WEEK)
    jump = (gap.abs() > stage.JUMP * before).rolling(WEEK).max() > 0
    news = filed.astype(float).rolling(WEEK + 1).max() > 0
    year = np.log(close).diff().rolling(simple.LOOKBACK, min_periods=simple.LOOKBACK - 5)
    strength = (year.sum() / (year.std() * np.sqrt(simple.LOOKBACK))).shift(WEEK)
    return {"gap": gap.rolling(WEEK).sum() / (before * np.sqrt(WEEK)), "usual": usual, "quiet": ~(jump | news), "strength": strength}


def table(t: dict) -> dict[str, np.ndarray]:
    """One row a week, one column a company: the reading at the week's last close, and what 1 pound bought at the next open made by the open a week later, next to its sector."""
    close, allowed = t["close"], t["allowed"]
    ends, now = weeks(close.index), readings(t)
    ends = ends[(close.index[ends] >= FIRST_START) & (ends >= simple.LOOKBACK)]
    ends, after = ends[:-1], ends[1:]
    last = t["open"].fillna(close.ffill())                           # if it stops trading, its last price
    a, b = last.iloc[ends + 1].to_numpy(), last.iloc[after + 1].to_numpy()
    ok = allowed.iloc[ends].to_numpy() & t["open"].iloc[ends + 1].notna().to_numpy() & np.isfinite(b / a)
    made = np.where(ok, b / a - 1, np.nan)
    sector = pd.factorize(t["sector"])[0]
    peers = np.full_like(made, np.nan)
    for s in np.unique(sector):
        mine = sector == s
        count = ok[:, mine].sum(axis=1)
        peers[:, mine] = np.divide(np.nansum(made[:, mine], axis=1), count, out=np.full(len(made), np.nan), where=count >= 5)[:, None]
    read = {k: v.iloc[ends].to_numpy() for k, v in now.items()}
    usual = read["usual"] * np.sqrt(simple.MONTH)
    size = np.divide(simple.WORTH, usual, out=np.zeros_like(usual), where=usual > 0)
    big = t["size"].iloc[ends].to_numpy() == "big"
    ok &= np.isfinite(peers) & (size > 0) & np.isfinite(read["gap"]) & np.isfinite(read["strength"])
    return read | {"ok": ok, "made": np.where(ok, made - peers, 0.0), "size": np.where(ok, size, 0.0), "big": big, "sector": sector, "day": close.index[ends],
                   "held": (close.index[after + 1] - close.index[ends + 1]).days.to_numpy()}


def sides(w: dict, joined: bool = True, line: float = GAP, quiet: bool = True) -> np.ndarray:
    """+1 to buy a dip, -1 to sell a jump, 0 for nothing."""
    fine = w["ok"] & (w["quiet"] if quiet else ~w["quiet"])
    buy, sell = fine & (w["gap"] <= -line), fine & (w["gap"] >= line)
    if joined:
        buy, sell = buy & (w["strength"] >= simple.LINE), sell & (w["strength"] <= -simple.LINE)
    return buy.astype(float) - sell


def worth(w: dict, costs: float = 1.0, holding: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Pounds made by buying each company each week, and by selling it, after costs. holding is a yearly charge on both sides, for a spread bettor."""
    fee = 2 * (np.where(w["big"], crowd.COST["big"], crowd.COST["smaller"]) + SECTOR_COST) * costs
    year = w["held"][:, None] / 365
    lend = np.where(w["big"], crowd.BORROW["big"], crowd.BORROW["smaller"]) * year * costs
    return w["size"] * (w["made"] - fee - holding * year), w["size"] * (-w["made"] - fee - lend - holding * year)


def weekly(w: dict, side: np.ndarray, **how) -> np.ndarray:
    """Pounds a week, with a crowded week's trades scaled down."""
    buy, sell = worth(w, **how)
    made = np.where(side > 0, buy, 0.0) + np.where(side < 0, sell, 0.0)
    return made.sum(axis=1) * np.minimum(1, MOST / np.maximum((side != 0).sum(axis=1), 1))


def random_ones(w: dict, side: np.ndarray, joined: bool = True, sets: int = 1000, seed: int = 1, costs: float = 1.0) -> np.ndarray:
    """Pounds a week with every trade swapped for a random company: same week, sector and side, no news, and the same kind of year if joined. One row a set."""
    rng, out = np.random.default_rng(seed), np.zeros((sets, len(side)))
    values = worth(w, costs)
    for k, row in enumerate(side):
        scale = min(1, MOST / max((row != 0).sum(), 1))
        for way, value in ((1, values[0][k]), (-1, values[1][k])):
            pool = w["ok"][k] & w["quiet"][k] & ((way * w["strength"][k] >= simple.LINE) if joined else True)
            for s in np.unique(w["sector"][row == way]):
                mine, count = np.flatnonzero(pool & (w["sector"] == s)), int(((row == way) & (w["sector"] == s)).sum())
                pick = rng.random((sets, len(mine))).argpartition(count - 1, axis=1)[:, :count]          # no company twice
                out[:, k] += scale * value[mine][pick].sum(axis=1)
    return out


def sharpe(pounds: np.ndarray) -> np.ndarray:
    return steady.ratio(pounds) * np.sqrt(52)


def luck(pounds: np.ndarray, days: pd.DatetimeIndex, draws: int = 10_000, seed: int = 1) -> float:
    return limit.luck(pd.Series(pounds, days).groupby(days.to_period("M")).sum(), draws, seed)


def summary(w: dict, side: np.ndarray, **how) -> dict:
    """Averages are in %, for a trade before any scaling."""
    made, on = weekly(w, side, **how), side != 0
    buy, sell = worth(w, **how)
    each = np.where(side > 0, buy, sell)[on] / w["size"][on] * 100
    return {"trades": int(on.sum()), "total": float(made.sum()), "sharpe": float(sharpe(made)), "fall": limit.fall(made), "won": float((each > 0).mean()) if on.any() else 0.0,
            "average": float(each.mean()) if on.any() else 0.0, "busiest": int(on.sum(axis=1).max()), "idle": float((~on.any(axis=1)).mean())}


def test(w: dict, joined: bool, line: float = GAP, sets: int = 1000, draws: int = 10_000) -> dict:
    side = sides(w, joined, line)
    random = sharpe(random_ones(w, side, joined, sets, costs=0.0))           # dips come in shares that just got wilder, so their trades are smaller and would win on costs alone
    got, free = summary(w, side), summary(w, side, costs=0.0)
    return got | {"before_costs": free["average"], "sharpe_before": free["sharpe"], "beats": float((random < free["sharpe"]).mean()), "fake": float(np.median(random)), "luck": luck(weekly(w, side), w["day"], draws)}


def passed(joined: dict, plain: dict) -> bool:
    return bool(joined["total"] > 0 and joined["beats"] >= .95 and joined["luck"] < .05 and joined["sharpe"] > plain["sharpe"])
