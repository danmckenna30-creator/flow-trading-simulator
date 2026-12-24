"""Steps 3 and 4 share this: turn wanted positions into profit, honestly.

Any algo can use it. It takes the position the algo wants at each close, and works out what
it would have made after waiting a day to trade and paying for every trade.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

COST_BP = 0.3          # about what the flow simulator charges for 20 million pounds of 10-year gilts
DAYS_A_YEAR = 252


def run(wanted: pd.Series, profit: pd.Series, value_of_a_bp: pd.Series, cost_bp: float = COST_BP) -> pd.DataFrame:
    """Daily results, in % of one unit.

    wanted         the position chosen at each close, using nothing after that close
    profit         what holding one unit made from the previous close to this one
    value_of_a_bp  how much a unit's price moves when its yield moves 1bp

    A position chosen at Monday's close is traded at Tuesday's close, so it first earns on
    Wednesday.
    """
    wanted = wanted.reindex(profit.index).ffill().fillna(0.0)
    held = wanted.shift(2).fillna(0.0)                       # what earned today's profit
    traded = (wanted.shift(1).fillna(0.0) - held).abs()      # bought or sold at today's close
    out = pd.DataFrame({"held": held, "traded": traded, "gross": held * profit})
    out["cost"] = traded * cost_bp * value_of_a_bp.reindex(profit.index)
    out["net"] = out["gross"] - out["cost"]
    return out


def score(result: pd.DataFrame) -> dict:
    """The figures that matter, per year where that makes sense."""
    net, years = result["net"], len(result) / DAYS_A_YEAR
    risk, total = net.std() * np.sqrt(DAYS_A_YEAR), net.cumsum()
    return {"return": net.sum() / years, "risk": risk, "ratio": net.sum() / years / risk if risk else 0.0,
            "luck": 2 * risk / np.sqrt(years),               # 19 times in 20, luck alone stays within this
            "worst_fall": float((total - total.cummax().clip(lower=0)).min()), "cost": result["cost"].sum() / years,
            "invested": float((result["held"] != 0).mean()), "years": years}
