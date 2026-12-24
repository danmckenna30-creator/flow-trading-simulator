"""Levels, step 1: the yields where each type of trend fund would have to switch sides.

A fund looking back 100 days compares tomorrow's yield with the yield 100 days before
tomorrow. We already know that number tonight, so we know its level before it matters.

Bonds rise when yields fall, so a fund holds gilts while the yield is below its level.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .fund_match import LOOKBACKS


def for_next_day(yields: pd.Series, lookbacks=LOOKBACKS) -> pd.DataFrame:
    """On each day, the level each type of fund will use on the next one."""
    return pd.DataFrame({n: yields.shift(n - 1) for n in lookbacks})


def level_map(yields: pd.Series, mix: pd.Series) -> pd.DataFrame:
    """Tonight's map, highest level first."""
    now, levels = yields.iloc[-1], for_next_day(yields).iloc[-1]
    out = pd.DataFrame({"level": levels, "away": (levels - now) * 100, "share": mix.reindex(levels.index)})
    out["holding"] = np.where(now < out["level"], "Long gilts", "Short gilts")
    return out.sort_values("level", ascending=False).rename_axis("lookback")


def balance(level_map: pd.DataFrame, at: float) -> float:
    """What trend money as a whole holds if the yield is at this point: +1 all long, -1 all short."""
    return float((np.where(at < level_map["level"], 1, -1) * level_map["share"]).sum())
