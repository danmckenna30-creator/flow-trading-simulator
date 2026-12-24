"""Riding the crowd: when small investors pile into a share with no news, can you ride it and get off in time?

The signal and the ways of getting off are in NOTES.md, and were written before looking at any returns.
Every table here has days down and shares across.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .periods import Locked

EARLY_END, MIDDLE_END = pd.Timestamp("2019-12-31"), pd.Timestamp("2022-12-31")
MONTH, NOISE_DAYS, WEEK, USUAL = 21, 60, 5, 40      # trading days. 40 is eight weeks
BIG, CROWD, NEWS_SHARE = 1.0, 2.0, 0.5
NEWS_BEFORE, NEWS_AFTER = 4, 1                      # companies have four business days to file
LONGEST, SLIP, CLOCK, HALF = 63, 0.10, 10, 0.5
GAIN, AGAIN = 0.20, 1 / 6                           # Dan's in and out: 100 to 120, back in at 140
AGAINST_DAYS = 21
COST = {"big": 0.0010, "smaller": 0.0020}           # each way
BORROW = {"big": 0.005, "smaller": 0.02}            # a year, to borrow shares and bet against them

NEVER, LEAVES, SLIPS, TIME, SLICES, IN_OUT = ("Never get off early", "Crowd leaves", "Price slips 10%", "Two weeks", "Slices", "In and out")
WAYS = [LEAVES, SLIPS, TIME, SLICES, IN_OUT]        # the five being compared
NOW, AFTER = "Bet against straight away", "Bet against after getting off"

# More ways, for changing the idea on the Crowd page. They weren't part of the test.
AFTER_DAYS = {f"Sell after {n} days": n for n in (5, 21, 42)}
SMALL_SLIPS = {f"Price slips {n}%": n / 100 for n in (5, 20)}
GAINS = {f"Sell once it's up {n}%": n / 100 for n in (10, 20)}
MORE = [*AFTER_DAYS, *SMALL_SLIPS, *GAINS]


# ── The signal ─────────────────────────────────────────────────────────────

def crowd_size(off: pd.DataFrame, days: int = WEEK) -> pd.DataFrame:
    """The last few days' off-exchange trading, as a multiple of the middle value of the eight weeks before it."""
    now = off.rolling(days, min_periods=max(days - 1, 1)).mean()
    return now / off.rolling(USUAL, min_periods=30).median().shift(days)


def filing_days(days: pd.DatetimeIndex, filed) -> np.ndarray:
    """True on trading days with a company filing. One made on a day off counts on the next trading day."""
    hit = np.zeros(len(days), bool)
    spots = days.searchsorted(pd.DatetimeIndex(filed))
    hit[spots[spots < len(days)]] = True
    return hit


def on_news(moves: pd.DataFrame, filed: pd.DataFrame, window: int) -> np.ndarray:
    """How much of the last `window` days' move came close to a filing, using only filings made by then.

    A day is close if there was a filing from one day before it to four days after. For the newest days, some of
    those four haven't happened yet, so only the ones that have are counted.
    """
    move, f = np.nan_to_num(moves.to_numpy()), filed.to_numpy().astype(int)
    count = np.vstack([np.zeros((1, f.shape[1]), int), f.cumsum(axis=0)])
    rows = np.arange(len(f))

    def any_filed(first, last):
        return count[np.minimum(last, len(f) - 1) + 1] - count[np.maximum(first, 0)] > 0

    settled = np.where(any_filed(rows - NEWS_AFTER, rows + NEWS_BEFORE), move, 0.0)
    total = np.zeros_like(move)
    if window > NEWS_BEFORE:                        # days old enough that all four days after them have passed
        run = np.vstack([np.zeros((1, move.shape[1])), settled.cumsum(axis=0)])
        total += run[np.maximum(rows - NEWS_BEFORE + 1, 0)] - run[np.maximum(rows - window + 1, 0)]
    for back in range(min(window, NEWS_BEFORE)):    # the newest days
        day = rows - back
        total += np.where((day >= 0)[:, None] & any_filed(day - NEWS_AFTER, rows), move[np.maximum(day, 0)], 0.0)
    return total


def similar(returns: pd.DataFrame, group: pd.Series, allowed: pd.DataFrame) -> pd.DataFrame:
    """The average return of each share's sector, using only companies in the index at the time.

    Companies that join later mostly do so because they went up a lot, so including them early compares with future winners.
    """
    return returns.where(allowed).T.groupby(group).transform("mean").T


def signals(close, volume, off, filed, group, allowed, window: int = MONTH, climb: float = BIG, crowd: float = CROWD) -> dict:
    """Which shares have climbed, without news, with a crowd piling in. Everything is known at that day's close.

    window is how many days of climbing to wait for, so a shorter one gets in earlier. climb is how big it has to
    be, in normal moves. crowd is how many times its usual level off-exchange trading has to reach.
    """
    r = np.log(close).diff()
    extra = r - similar(r, group, allowed)
    move = extra.rolling(window, min_periods=max(int(0.85 * window), 1)).sum()
    normal = extra.rolling(NOISE_DAYS, min_periods=45).std().shift(window) * np.sqrt(window)
    days = min(window, WEEK)
    small, every = crowd_size(off, days), crowd_size((volume - off).clip(lower=0), days)
    return {"big": (move > 0) & (move >= climb * normal), "quiet": on_news(extra, filed, window) < NEWS_SHARE * move,
            "crowd": (small >= crowd) & (small > every), "size": small, "excess": extra}


def starts(fire: pd.DataFrame, allowed: pd.DataFrame, gap: int = LONGEST + MONTH) -> list[tuple[int, int]]:
    """The first day of each ride, as (day, share). The same share can't start again until `gap` days later."""
    out = []
    hits = (fire & allowed).to_numpy()
    for share in np.flatnonzero(hits.any(axis=0)):
        last = -gap
        for day in np.flatnonzero(hits[:, share]):
            if day - last >= gap:
                out.append((int(day), int(share)))
                last = day
    return sorted(out)


# ── Getting off ────────────────────────────────────────────────────────────

def exits(price: np.ndarray, crowd: np.ndarray) -> dict[str, int]:
    """How many days after getting in each way gets off. Day 0 is the close we get in at.

    A sign seen at one close is acted on at the next.
    """
    last = len(price) - 1
    slipped = np.flatnonzero(price <= np.maximum.accumulate(price) * (1 - SLIP))
    left = np.flatnonzero(crowd <= np.maximum.accumulate(np.nan_to_num(crowd)) * HALF)
    act = lambda hit: min(int(hit[0]) + 1, last) if len(hit) else last
    return {NEVER: last, LEAVES: act(left), SLIPS: act(slipped), TIME: min(CLOCK, last)}


def in_and_out(price: np.ndarray, other: np.ndarray, cost: float) -> tuple[float, int]:
    """Sell after a 20% gain, get back in once it's up another sixth, and stop for good after a 10% slip."""
    made, peak, mark, holding, bought = 0.0, price[0], price[0], True, 0
    last, act = len(price) - 1, None
    for day in range(1, len(price)):
        if act:                                     # do what was decided at the last close
            if holding:
                made += price[day] / price[bought] - other[day] / other[bought] - 2 * cost
            holding, bought, mark = not holding, day, price[day]
            if act == "stop":
                return made, day
            act = None
        peak = max(peak, price[day])
        if price[day] <= peak * (1 - SLIP):
            if not holding:
                return made, day
            act = "stop"
        elif holding and price[day] >= mark * (1 + GAIN) or not holding and price[day] >= mark * (1 + AGAIN):
            act = "switch"
    if holding:
        made += price[last] / price[bought] - other[last] / other[bought] - 2 * cost
    return made, last


def more_exits(price: np.ndarray) -> dict[str, int]:
    """The same as exits, for the ways in MORE."""
    last, peak = len(price) - 1, np.maximum.accumulate(price)
    act = lambda hit: min(int(np.argmax(hit)) + 1, last) if hit.any() else last
    return {way: min(days, last) for way, days in AFTER_DAYS.items()} | {way: act(price <= peak * (1 - slip)) for way, slip in SMALL_SLIPS.items()} | \
        {way: act(price >= price[0] * (1 + gain)) for way, gain in GAINS.items()}


def ride(price: np.ndarray, other: np.ndarray, crowd: np.ndarray, size: str) -> dict[str, float]:
    """Profit in % for every way of getting off, compared with similar shares, after costs.

    price and other start at the close we get in at. The first LONGEST days are the ride. Anything after is for betting against.
    """
    cost, end = COST[size], min(LONGEST, len(price) - 1)
    gain = lambda a, b: price[b] / price[a] - other[b] / other[a]
    off = exits(price[:end + 1], crowd[:end + 1])
    out = {way: gain(0, day) - 2 * cost for way, day in off.items()}
    out |= {way: gain(0, day) - 2 * cost for way, day in more_exits(price[:end + 1]).items()}
    out[SLICES] = float(np.mean([out[w] for w in (LEAVES, SLIPS, TIME)]))
    out[IN_OUT], off[IN_OUT] = in_and_out(price[:end + 1], other[:end + 1], cost)
    off[SLICES] = max(off[w] for w in (LEAVES, SLIPS, TIME))

    def against(start):
        stop = min(start + AGAINST_DAYS, len(price) - 1)
        return -gain(start, stop) - 2 * cost - BORROW[size] * (stop - start) / 252 if stop > start else np.nan

    out[NOW] = against(0)
    out |= {f"{AFTER}: {way}": against(off[way]) for way in WAYS}
    out |= {f"days: {way}": off[way] for way in (NEVER, *WAYS)}
    return {k: v * 100 if not k.startswith("days") else v for k, v in out.items()}


# ── Scoring ────────────────────────────────────────────────────────────────

def stretch(table: pd.DataFrame, name: str, unlock: bool = False) -> pd.DataFrame:
    """One period's rides, by the day they started. A ride only counts if everything about it ended inside the period."""
    if name == "early":
        return table[table["ends"] <= EARLY_END]
    if name == "middle" and unlock:
        return table[(table["start"] > EARLY_END) & (table["ends"] <= MIDDLE_END)]
    if name == "final" and unlock:
        return table[table["start"] > MIDDLE_END]
    raise Locked("These years stay locked until the early years have been passed.")


def chance_of_nothing(profit: pd.Series, when: pd.Series, runs: int = 10_000, seed: int = 1) -> float:
    """How likely it is that the true average is zero or less. Resamples whole quarters, because rides overlap."""
    by = profit.groupby(when.dt.to_period("Q")).agg(["sum", "count"]).to_numpy()
    total = by[np.random.default_rng(seed).integers(len(by), size=(runs, len(by)))].sum(axis=1)
    return float((total[:, 0] / total[:, 1] <= 0).mean())


def beats(real: pd.DataFrame, pool: pd.DataFrame, way: str, sets: int = 1000, seed: int = 1) -> tuple[float, float]:
    """How often the real rides beat the same number of big climbs picked at random, matched by year and company size."""
    rng, total = np.random.default_rng(seed), np.zeros(sets)
    groups = {k: g[way].dropna().to_numpy() for k, g in pool.groupby([pool["start"].dt.year, "size"])}
    count = 0
    for key, g in real.groupby([real["start"].dt.year, "size"]):
        if len(groups.get(key, [])):
            total += rng.choice(groups[key], (sets, len(g))).sum(axis=1)
            count += len(g)
    return float((real[way].mean() > total / max(count, 1)).mean()), float(total.mean() / max(count, 1))


def summary(real: pd.DataFrame, pool: pd.DataFrame, way: str) -> dict:
    p = real[way].dropna()
    share, fake = beats(real, pool, way)
    return {"rides": len(p), "average": float(p.mean()), "give": float(2 * p.std() / np.sqrt(len(p))), "swing": float(p.std()),
            "won": float((p > 0).mean()), "worst": float(p.quantile(0.05)), "fake": fake, "beats": share,
            "chance_of_nothing": chance_of_nothing(p, real.loc[p.index, "start"]), "per_risk": float(p.mean() / p.std())}


def passed(s: dict) -> bool:
    return bool(s["beats"] >= 0.95 and s["chance_of_nothing"] < 0.05)


# ── Getting in earlier ─────────────────────────────────────────────────────

WINDOWS, CLIMBS, CROWDS = [1, 3, 5, 10, 21], [0.0, 1.0], [1.5, 2.0, 3.0]        # 30 signals, times 5 ways of getting off


def certainty(profit: np.ndarray) -> np.ndarray:
    """The average divided by how far luck could move it. Works down the first axis."""
    return profit.mean(axis=0) / (profit.std(axis=0, ddof=1) / np.sqrt(len(profit)))


def search(found: dict, pool: pd.DataFrame, worlds: int = 500, seed: int = 1) -> dict:
    """Try every version, and compare the best with the best you'd get from trying as many on random days.

    found maps each signal to its rides. pool is rides started on random days. In each pretend world, every signal
    gets the same number of random rides, from the same quarters and company sizes.
    """
    rng, lucky = np.random.default_rng(seed), np.full(worlds, -np.inf)
    key = lambda t: list(zip(t["start"].dt.to_period("Q").astype(str), t["size"]))
    groups = pd.Series(range(len(pool)), index=pd.MultiIndex.from_tuples(key(pool))).groupby(level=[0, 1]).apply(np.array)
    profit, rows = pool[WAYS].to_numpy(), []
    for signal, t in found.items():
        score = certainty(t[WAYS].to_numpy())
        for way, sure in zip(WAYS, score):
            rows.append({"window": signal[0], "climb": signal[1], "crowd": signal[2], "way": way, "rides": len(t),
                         "average": float(t[way].mean()), "won": float((t[way] > 0).mean()), "sure": float(sure)})
        counts = pd.Series(key(t)).value_counts()
        for world in range(worlds):
            picks = np.concatenate([rng.choice(groups[k], n) for k, n in counts.items() if k in groups.index])
            lucky[world] = max(lucky[world], certainty(profit[picks]).max())
    table = pd.DataFrame(rows).sort_values("sure", ascending=False)
    best = table.iloc[0].to_dict()
    beaten = float((best["sure"] > lucky).mean())
    return {"tried": len(table), "best": best, "lucky": float(np.median(lucky)), "beats": beaten,
            "passed": bool(beaten >= 0.95 and best["average"] > 0), "table": table}
