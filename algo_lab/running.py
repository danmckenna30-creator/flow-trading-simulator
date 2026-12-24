"""The best version of each idea, running from 24 December 2026 on practice money.

The versions were frozen that day. Everything is worked out from published prices, so nothing is written down by
hand. Profits are in % of the amount traded, after costs. Changing a rule here would defeat the point.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import auction_trade, backtest, crowd, gilts, level_test, momentum, trend

FROZEN = pd.Timestamp("2026-12-24")


def book(doing: str, trades: list[dict]) -> dict:
    """trades is a list of {profit, open}. Profit so far counts open ones at the last price."""
    return {"doing": doing, "closed": sum(not t["open"] for t in trades), "open": sum(t["open"] for t in trades),
            "profit": float(sum(t["profit"] for t in trades))}


def trend_book(curve: pd.DataFrame, sonia: pd.Series) -> dict:
    curve = curve.dropna(subset=["5Y", "10Y"])
    wanted = trend.positions(curve["10Y"])[trend.NORMAL]
    profit = gilts.daily_profit(curve, sonia)["total"].loc[wanted.index[0]:]
    day = backtest.run(wanted, profit, gilts.value_of_a_bp(curve["10Y"]))
    since = day[day.index > FROZEN]
    side = "Buying" if wanted.iloc[-1] > 0 else "Selling"
    changed = wanted.index[wanted.ne(wanted.shift()).to_numpy().nonzero()[0][-1]]
    out = book(f"{side} 10-year gilts since {changed.day} {changed:%b %Y}", [{"profit": since["net"].sum(), "open": True}] if len(since) else [])
    return out | {"closed": int((since["traded"] > 0).sum())}


def levels_book(commodities: dict[str, pd.Series], mix: pd.Series) -> dict:
    trades = []
    for price in commodities.values():
        money = level_test.switches(price) @ mix
        for day in money.index[(money.abs() >= level_test.BIG) & (money.index > FROZEN)]:
            start = price.index.get_loc(day)
            end = min(start + level_test.AHEAD, len(price) - 1)
            trades.append({"open": end < start + level_test.AHEAD,
                           "profit": np.sign(money[day]) * (price.iloc[end] / price.iloc[start] - 1) * 100 - 2 * momentum.COST})
    count = sum(t["open"] for t in trades)
    return book(f"In {count} trade{'s' if count != 1 else ''}" if count else "Waiting for a big switch", trades)


def auctions_book(curve: pd.DataFrame, fed_funds: pd.Series, calendar) -> dict:
    table = auction_trade.live(curve, fed_funds, calendar)
    on = table[table["status"] != "Waiting"]
    waiting = table[table["status"] == "Waiting"]
    doing = "Short 10-year Treasuries" if (on["status"] == "Open").any() else \
        f"Sells on {waiting.iloc[0]['sell'].day} {waiting.iloc[0]['sell']:%b}" if len(waiting) else "Waiting for new dates"
    return book(doing, [{"open": s == "Open", "profit": d / auction_trade.SIZE * 100} for s, d in zip(on["status"], on["dollars"])])


def momentum_book(history: dict, dates: pd.DataFrame) -> dict:
    """Follow the chasing moves, which did a little better than betting against them."""
    trades = []
    for market, (price, held) in history.items():
        daily = momentum.parts(price, held, market, dates)
        price = price[price > 0].dropna()
        ends = momentum.month_ends(daily.index)
        months = daily.iloc[ends]
        for k, spot in enumerate(ends):
            if months.index[k] <= FROZEN or spot + 1 >= len(price):
                continue
            score = np.mean([momentum.rank(months[p].iloc[k], months[p].to_numpy()[:k]) for p in momentum.PARTS])
            if months["size"].iloc[k] >= momentum.BIG and score >= momentum.CHASING:
                last = ends[k + 1] + 1 if k + 1 < len(ends) else len(price)
                leave = min(last, len(price) - 1)
                trades.append({"open": last >= len(price),
                               "profit": months["side"].iloc[k] * (price.iloc[leave] / price.iloc[spot + 1] - 1) * 100 - 2 * momentum.COST})
    count = sum(t["open"] for t in trades)
    return book(f"In {count} market{'s' if count != 1 else ''}" if count else "Picks at each month end", trades)


def crowd_book(found: list[dict]) -> dict:
    """Ride every crowd the best version finds, with in and out. Followed by scripts/update_crowd.py."""
    trades = []
    for c in found:
        price, similar = (np.array(c[k][c["start"] + 1:][:crowd.LONGEST + 1]) for k in ("price", "similar"))      # in at the next close
        if len(price) == 0:
            continue
        made, day = crowd.in_and_out(price, similar, crowd.COST[c["size"]])
        trades.append({"open": len(price) <= crowd.LONGEST and day == len(price) - 1, "profit": made * 100})
    count = sum(t["open"] for t in trades)
    return book(f"Riding {count} share{'s' if count != 1 else ''}" if count else "Waiting for a crowd", trades)
