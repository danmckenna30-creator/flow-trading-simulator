"""Steps 2 and 3. The filter that turns noisy yields into buy or sell, and how much to trade.

Today's yield minus the yield 100 days ago is the sum of the last 100 daily moves. Divide by
100 and it is their average. Averaging is a low-pass filter: the day-to-day noise mostly
cancels and the slow drift is left.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest, gilts, periods

# All chosen before seeing any results. See NOTES.md
LOOKBACK = 100         # days
NOISE_DAYS = 60        # days used to measure how noisy it is now
USUAL_NOISE = 5.0      # bp a day
BIGGEST = 2.0          # never hold more than this many units

NORMAL, SMALLER, SIT_OUT = "Trade normally", "Smaller when noisy", "Sit out when noisy"
HOLD = "Buy and hold"


def drift(yields: pd.Series, lookback: int = LOOKBACK) -> pd.Series:
    """The filtered signal: the average daily move in bp. Uses nothing after that day."""
    return (yields - yields.shift(lookback)) * 100 / lookback


def decide(yields: pd.Series, lookback: int = LOOKBACK) -> pd.Series:
    """+1 to buy gilts when yields have been falling, -1 to sell when they have been rising.

    If the yield is exactly where it was, keep the last decision.
    """
    direction = -np.sign(drift(yields, lookback).round(9)).dropna()
    return direction.replace(0, np.nan).ffill().dropna().rename("decision")


def switches(decision: pd.Series) -> int:
    return int((decision.diff().abs() > 0).sum())


def signal_to_noise(yields: pd.Series, lookback: int = LOOKBACK) -> float:
    """How big the average drift is next to what pure noise would leave behind.

    If yields were a coin toss with no trend at all, this would come out at about 1.
    """
    moves = yields.diff().dropna() * 100
    left_by_noise = moves.std() / np.sqrt(lookback)
    return float(np.sqrt((drift(yields, lookback).dropna() ** 2).mean()) / left_by_noise)


def range_from_noise(yields: pd.Series, lookback: int = LOOKBACK, runs: int = 400, seed: int = 1) -> tuple[float, float]:
    """The same score for yields that are coin tosses: nine runs in ten land in this range."""
    rng, scores = np.random.default_rng(seed), []
    for _ in range(runs):
        fake = pd.Series(np.cumsum(rng.standard_normal(len(yields))) / 100)
        scores.append(signal_to_noise(fake, lookback))
    return tuple(np.percentile(scores, [5, 95]))


# ── Step 3: how much ───────────────────────────────────────────────────────

def noise(yields: pd.Series) -> pd.Series:
    """How much yields have wobbled a day lately, in bp."""
    return (yields.diff() * 100).rolling(NOISE_DAYS).std()


def positions(yields: pd.Series, lookback: int = LOOKBACK) -> pd.DataFrame:
    """The position each version wants at each close. +1 is one unit bought, -1 is one unit sold.

    They all make the same call on direction. Only the size changes. They start together, once
    there is a year of noise to compare with.
    """
    now, call = noise(yields), decide(yields, lookback)
    noisiest_quarter = now.expanding(min_periods=250).quantile(0.75)      # only days seen so far
    out = pd.DataFrame({NORMAL: call,
                        SMALLER: call * (USUAL_NOISE / now).clip(upper=BIGGEST),
                        SIT_OUT: call.where(now <= noisiest_quarter, 0.0)})
    return out[noisiest_quarter.reindex(out.index).notna()]


def compare(history: pd.DataFrame, sonia: pd.Series) -> dict[str, pd.DataFrame]:
    """Every version, and buying and holding, over exactly the same days."""
    yields, wanted = history["10Y"], positions(history["10Y"])
    profit = gilts.daily_profit(history, sonia)["total"].loc[wanted.index[0]:]
    wanted[HOLD] = 1.0
    return {name: backtest.run(wanted[name], profit, gilts.value_of_a_bp(yields)) for name in wanted}


def exam(history: pd.DataFrame, sonia: pd.Series, name: str, unlock: bool = False) -> dict[str, pd.DataFrame]:
    """The same comparison, scored only on the days inside one period.

    The filter still looks back into earlier years, as it would have at the time.
    """
    days = periods.period(history, name, unlock).index
    everything = compare(periods.known_by(history, name, unlock), sonia)
    return {n: r.loc[r.index.isin(days)] for n, r in everything.items()}


def best(results: dict[str, pd.DataFrame]) -> str:
    """The version that goes on to the final exam: the best return per unit of risk."""
    return max((NORMAL, SMALLER, SIT_OUT), key=lambda n: backtest.score(results[n])["ratio"])


def passes(algo: dict, hold: dict) -> dict[str, bool]:
    """The two things the final exam asks for. Both were written down before it was run."""
    return {"beats buying and holding": algo["ratio"] > hold["ratio"],
            "more than luck could explain": algo["return"] > algo["luck"]}
