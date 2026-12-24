"""Auctions, steps 1 and 2: do yields rise into a government bond auction and fall after it?

Line up every auction, look at the yield for a few days either side, and take the average. Then do
the same with fake auction dates, to see what ordinary days would have given.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DAYS = 5                                    # trading days either side
LAST = pd.Timestamp("2026-10-31")           # so the answer doesn't change when new data arrives
PAPER = pd.Timestamp("2010-01-01")          # a 2025 paper says the fall after auctions stopped here


def windows(yields: pd.Series) -> pd.DataFrame:
    """For every trading day: how far the yield is, in bp, from where it was DAYS before that day."""
    start = yields.shift(DAYS)
    return pd.DataFrame({k: (yields.shift(-k) - start) * 100 for k in range(-DAYS, DAYS + 1)}).dropna()


def moves(window: pd.DataFrame) -> pd.DataFrame:
    """The rise into each day, the fall after it, and the two added up."""
    rise, fall = window[0], window[0] - window[DAYS]
    return pd.DataFrame({"rise": rise, "fall": fall, "total": rise + fall})


def fake_choices(days: pd.DatetimeIndex, auctions: pd.DatetimeIndex) -> list[np.ndarray]:
    """For each auction, the positions of days that could stand in for it: the same quarter, and not near a real one."""
    spots = days.get_indexer(auctions)
    near = np.zeros(len(days), bool)
    for s in spots:
        near[max(s - DAYS, 0): s + DAYS + 1] = True
    quarter = days.to_period("Q")
    return [np.flatnonzero((quarter == quarter[s]) & ~near) for s in spots]


def chance_of_nothing(totals: pd.Series, runs: int = 10_000, seed: int = 1) -> float:
    """How likely it is that the true total is zero or less, from resampling the auctions."""
    pick = np.random.default_rng(seed).integers(len(totals), size=(runs, len(totals)))
    return float((totals.to_numpy()[pick].mean(axis=1) <= 0).mean())


def test(yields: pd.Series, auctions, sets: int = 1000, seed: int = 1) -> dict:
    """The average shape around real auctions, next to many sets of fake dates."""
    window = windows(yields[yields.index <= LAST].dropna())
    days = pd.DatetimeIndex(auctions)
    days = days[days.isin(window.index)]
    choices, rng = fake_choices(window.index, days), np.random.default_rng(seed)
    kept = [k for k, c in enumerate(choices) if len(c)]
    days, choices = days[kept], [choices[k] for k in kept]
    picks = np.column_stack([rng.choice(c, sets) for c in choices])        # one row per fake set

    each, fake_each = moves(window.loc[days]), moves(window)
    real = each.mean()
    fakes = pd.DataFrame({c: fake_each[c].to_numpy()[picks].mean(axis=1) for c in each})
    shapes = window.to_numpy()[picks].mean(axis=1)
    shape = pd.DataFrame({"real": window.loc[days].mean(), "low": np.percentile(shapes, 5, axis=0),
                          "middle": shapes.mean(axis=0), "high": np.percentile(shapes, 95, axis=0)})
    return {"count": len(days), "first": days[0], "last": days[-1], "shape": shape, "each": each,
            "moves": real, "fake": fakes.mean(), "beats": (real > fakes).mean(),
            "error": each.std() / np.sqrt(len(each)), "chance_of_nothing": chance_of_nothing(each["total"])}


def passed(result: dict) -> bool:
    return bool(result["beats"]["total"] >= 0.95 and result["chance_of_nothing"] < 0.05)


# ── Step 3a: is it the auction, or just that week of the month? ─────────────

NOISE_DAYS = 60
AUCTION, WEEK, UNSURE = "It's the auction", "It's just the week", "Can't tell"


def stand_ins(days: pd.DatetimeIndex, auctions: pd.DatetimeIndex, first: str, last: str) -> pd.DatetimeIndex:
    """One day for each month without an auction: the same trading day of the month as the nearest auction."""
    months, out = days.to_period("M"), []
    spots = days.get_indexer(auctions)
    nth = pd.Series(range(len(days)), days).groupby(months).cumcount()
    for month in pd.period_range(first, last, freq="M").difference(auctions.to_period("M")):
        inside = np.flatnonzero(months == month)
        if len(inside):
            nearest = auctions[np.abs(auctions - (month.start_time + pd.Timedelta(days=14))).argmin()]
            spot = inside[min(nth[nearest], len(inside) - 1)]
            if np.abs(spots - spot).min() > DAYS:
                out.append(days[spot])
    return pd.DatetimeIndex(out)


def same_week(yields: pd.Series, auctions, first: str = "1980-01", last: str = "2008-12", runs: int = 10_000, seed: int = 1) -> dict:
    """The rise into auctions, next to the same week in months that had none."""
    usual = yields.diff().rolling(NOISE_DAYS).std().shift(DAYS) * 100
    rise = (yields - yields.shift(DAYS)) * 100
    table = pd.DataFrame({"rise": rise, "size": rise / usual}).dropna()
    auctions = pd.DatetimeIndex(auctions)
    auctions = auctions[(auctions.to_period("M") >= first) & (auctions.to_period("M") <= last) & auctions.isin(table.index)]
    sold, none = table.loc[auctions], table.loc[stand_ins(table.index, auctions, first, last)]

    rng = np.random.default_rng(seed)
    a, b = (t["size"].to_numpy()[rng.integers(len(t), size=(runs, len(t)))].mean(axis=1) for t in (sold, none))
    out = {"sold": sold, "none": none, "gap": float(sold["size"].mean() - none["size"].mean()),
           "chance_gap": float((a - b <= 0).mean()), "chance_sold": float((a <= 0).mean()), "chance_none": float((b <= 0).mean())}
    out["verdict"] = AUCTION if out["chance_gap"] < 0.05 else WEEK if out["chance_none"] < 0.05 else UNSURE
    return out


# ── Step 4: gilts ──────────────────────────────────────────────────────────

GILTS_TO = pd.Timestamp("2026-11-30")


def chance_by_month(values: pd.Series, runs: int = 10_000, seed: int = 1) -> float:
    """Like chance_of_nothing, but resamples whole months, because some gilt auctions are days apart."""
    months = values.groupby(values.index.to_period("M")).agg(["sum", "count"]).to_numpy()
    total = months[np.random.default_rng(seed).integers(len(months), size=(runs, len(months)))].sum(axis=1)
    return float((total[:, 0] / total[:, 1] <= 0).mean())


def gilt_test(yields: pd.Series, sold, sets: int = 1000, seed: int = 1) -> dict:
    """The rise into gilt auctions, next to fake dates. Only the days up to the auction are looked at."""
    y = yields[yields.index <= GILTS_TO].dropna()
    path = pd.DataFrame({k: (y.shift(-k) - y.shift(DAYS)) * 100 for k in range(-DAYS, 1)}).dropna()
    days = pd.DatetimeIndex(sold)
    days = days[days.isin(path.index)]
    choices, rng = fake_choices(path.index, days), np.random.default_rng(seed)
    kept = [k for k, c in enumerate(choices) if len(c)]          # the rest have no quiet day in the same quarter
    shapes = path.to_numpy()[np.column_stack([rng.choice(choices[k], sets) for k in kept])].mean(axis=1)
    rise, compared = path.loc[days, 0], path.loc[days[kept]]
    shape = pd.DataFrame({"real": compared.mean(), "low": np.percentile(shapes, 5, axis=0), "high": np.percentile(shapes, 95, axis=0)})
    return {"count": len(days), "compared": len(kept), "first": days[0], "last": days[-1], "rise": rise, "shape": shape,
            "fake": float(shapes[:, -1].mean()), "beats": float((compared[0].mean() > shapes[:, -1]).mean()),
            "chance_of_nothing": chance_by_month(rise)}


def gilts_passed(result: dict) -> bool:
    return bool(result["beats"] >= 0.95 and result["chance_of_nothing"] < 0.05)
