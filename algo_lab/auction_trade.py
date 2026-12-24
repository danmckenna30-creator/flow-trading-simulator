"""Auctions, steps 3b and 5: sell before the auction, buy back on the day, and pay what it really costs.

Sell at the close five trading days before a US 10-year auction and buy back at the close on
auction day. The rule was frozen on 24 December 2026. Don't change it while it is being tracked.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay

from . import auctions, gilts

FROZEN = pd.Timestamp("2026-12-24")         # only auctions after this count
HOLD = 5                                    # trading days
COST_BP = 0.3                               # each way
SIZE = 10_000_000                           # dollars of 10-year bonds
LOOK_BACK = pd.Timestamp("2027-04-30")      # when to first judge it


class _Closed(AbstractHolidayCalendar):
    rules = [*USFederalHolidayCalendar.rules, GoodFriday]


TRADING_DAY = CustomBusinessDay(calendar=_Closed())


def results(curve: pd.DataFrame, overnight: pd.Series, sold, bought, closed: bool = True) -> pd.DataFrame:
    """Profit on short trades, in bp. sold and bought are row numbers in the yield table.

    move   what the change in yield made
    carry  the overnight rate earned, minus the bond's interest paid
    cost   getting in, and out if the trade is closed
    """
    sold, bought = np.atleast_1d(sold), np.atleast_1d(bought)
    y = curve["10Y"]
    daily = gilts.daily_profit(curve, overnight)
    total = pd.concat([pd.DataFrame(0.0, y.index[:1], daily.columns), daily]).cumsum().to_numpy()
    made = -(total[bought] - total[sold])                                   # short, so the signs flip
    price, interest, funding = (made[:, daily.columns.get_loc(c)] for c in ("price", "interest", "funding"))
    bp = gilts.value_of_a_bp(y).to_numpy()[sold]
    out = pd.DataFrame({"sold": y.index[sold], "bought": y.index[bought], "in": y.to_numpy()[sold], "out": y.to_numpy()[bought],
                        "move": price / bp, "carry": (interest + funding) / bp, "cost": -COST_BP * (2 if closed else 1)})
    out["net"] = out["move"] + out["carry"] + out["cost"]
    out["per_bp"] = bp / 100 * SIZE                                         # dollars
    out["dollars"] = out["net"] * out["per_bp"]
    return out


def every_day(curve: pd.DataFrame, overnight: pd.Series) -> pd.DataFrame:
    """The same trade as if every single day had been an auction day. The fake dates pick from this."""
    curve = curve.dropna(subset=["5Y", "10Y"])
    end = np.arange(HOLD, len(curve))
    return results(curve, overnight, end - HOLD, end).set_index("bought", drop=False).rename_axis("date")


def test(curve: pd.DataFrame, overnight: pd.Series, sold, sets: int = 1000, seed: int = 1) -> dict:
    """Every past auction traded, next to the same trade on fake dates."""
    table = every_day(curve[curve.index <= auctions.LAST], overnight)
    days = pd.DatetimeIndex(sold)
    days = days[days.isin(table.index)]
    choices, rng = auctions.fake_choices(table.index, days), np.random.default_rng(seed)
    fakes = table["net"].to_numpy()[np.column_stack([rng.choice(c, sets) for c in choices if len(c)])].mean(axis=1)
    trades = table.loc[days]
    net = trades["net"]
    return {"trades": trades, "beats": float((net.mean() > fakes).mean()), "fake": float(fakes.mean()),
            "chance_of_nothing": auctions.chance_of_nothing(net), "won": float((net > 0).mean()),
            "needed": int(np.ceil((2 * net.std() / net.mean()) ** 2)) if net.mean() > 0 else None}


def passed(result: dict) -> bool:
    return bool(result["beats"] >= 0.95 and result["chance_of_nothing"] < 0.05)


def sell_day(auction: pd.Timestamp) -> pd.Timestamp:
    """Five US trading days before the auction."""
    return auction - HOLD * TRADING_DAY


def live(curve: pd.DataFrame, overnight: pd.Series, calendar) -> pd.DataFrame:
    """Every auction since the rule was frozen: waiting, open or closed, from published yields only."""
    curve = curve.dropna(subset=["5Y", "10Y"])
    days, rows = curve.index, []
    for auction in pd.DatetimeIndex(calendar):
        if auction <= FROZEN:
            continue
        row = {"auction": auction, "sell": sell_day(auction), "status": "Waiting"}
        if auction in days:
            end = days.get_loc(auction)
            row |= {"status": "Closed", **results(curve, overnight, end - HOLD, end).iloc[0].to_dict()}
            row["sell"] = row["sold"]
        elif days[-1] >= row["sell"]:
            row |= {"status": "Open", **results(curve, overnight, days.searchsorted(row["sell"]), len(days) - 1, False).iloc[0].to_dict()}
        rows.append(row)
    return pd.DataFrame(rows, columns=["auction", "sell", "status", "in", "out", "move", "carry", "cost", "net", "dollars"])
