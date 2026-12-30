"""The numbers behind one market's own page. Plain Python, no Streamlit."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import signals

# How far back, in calendar terms. The first three use prices through the day.
SPANS = {"1D": None, "1W": pd.DateOffset(weeks=1), "1M": pd.DateOffset(months=1), "3M": pd.DateOffset(months=3), "6M": pd.DateOffset(months=6),
         "YTD": None, "1Y": pd.DateOffset(years=1), "5Y": pd.DateOffset(years=5), "All": None}
WORDS = {"1D": "on the day", "1W": "over a week", "1M": "over a month", "3M": "over three months", "6M": "over six months", "YTD": "this year",
         "1Y": "over a year", "5Y": "over five years", "All": "since the data starts"}
YEAR = 252                                           # trading days


def joined(history: pd.Series, recent: pd.Series) -> pd.Series:
    """The long history, with the front page's newer closes on the end, so the two pages always agree."""
    history, recent = history.dropna(), recent.dropna()
    out = pd.concat([history, recent])
    return out[~out.index.duplicated(keep="last")].sort_index()


def since(daily: pd.Series, span: str) -> pd.Series:
    """The closes in one time frame, starting from the close before it began, so the change is right."""
    last = daily.index[-1]
    if span == "All":
        return daily
    start = pd.Timestamp(last.year, 1, 1) - pd.Timedelta(days=1) if span == "YTD" else last - (SPANS[span] or pd.Timedelta(days=1))
    return daily.iloc[max(daily.index.searchsorted(start, side="right") - 1, 0):]


def session(bars: pd.Series, span: str) -> pd.Series:
    """Prices through the day, in London time. 1D is the newest day that traded, whenever that was."""
    if bars.empty:
        return bars
    bars = bars.tz_convert("Europe/London").tz_localize(None)
    if span != "1D":
        return bars[bars.index > bars.index[-1] - SPANS[span]]
    gaps = bars.index.to_series().diff() > pd.Timedelta(minutes=45)           # a market's day is a run of prices with no long gap
    start = bars.index[gaps][-1] if gaps.any() else bars.index[0]
    return bars[bars.index >= max(start, bars.index[-1] - pd.Timedelta(hours=24))]


def day_marks(bars: pd.Series, most: int = 5) -> tuple[list[int], list[str]]:
    """Where each day starts, for a chart that leaves out the hours a market is shut."""
    starts = [k for k in range(len(bars)) if k == 0 or bars.index[k].date() != bars.index[k - 1].date()]
    starts, every = starts[::int(np.ceil(len(starts) / most))], len(bars) / 8
    starts = [k for n, k in enumerate(starts) if n == 0 or k - starts[n - 1] >= every]          # a half day would put two labels on top of each other
    return starts, [f"{bars.index[k].day} {bars.index[k]:%b}" for k in starts]


def thin(prices: pd.Series, most: int = 1500) -> pd.Series:
    """Few enough points to draw smoothly on a phone. Always keeps the newest."""
    step = int(np.ceil(len(prices) / most))
    return prices if step <= 1 else prices.iloc[(len(prices) - 1) % step::step]


def change(prices: pd.Series) -> float:
    """From first to last, in %. Missing if it started at or below zero, as US oil did for a day in 2020."""
    return round((prices.iloc[-1] / prices.iloc[0] - 1) * 100, 6) + 0.0 if len(prices) > 1 and prices.iloc[0] > 0 else np.nan


def facts(daily: pd.Series) -> dict:
    """Where the price sits and how much it moves."""
    year, moves, last = daily.tail(YEAR), daily.tail(YEAR + 1).pct_change().dropna(), daily.iloc[-1]
    high, low = year.max(), year.min()
    fall = year / year.cummax() - 1
    average = {n: daily.tail(n).mean() if len(daily) >= n else np.nan for n in (50, 200)}
    return {"last": last, "high": high, "low": low, "high_on": year.idxmax(), "low_on": year.idxmin(),
            "place": (last - low) / (high - low) if high > low else np.nan, "from_high": (last / high - 1) * 100,
            "normal_day": moves.tail(60).std() * 100, "vol": moves.tail(60).std() * YEAR ** .5 * 100, "usual_vol": moves.std() * YEAR ** .5 * 100,
            "worst_fall": fall.min() * 100, "worst_on": fall.idxmin(), "average": average,
            "against": {n: (last / a - 1) * 100 for n, a in average.items()},
            "best_day": (moves.idxmax(), moves.max() * 100), "worst_day": (moves.idxmin(), moves.min() * 100)}


def years(daily: pd.Series, most: int = 12) -> pd.Series:
    """The change in each calendar year, in %. This year is so far. A year is left out if its start isn't there."""
    ends = daily.groupby(daily.index.year).last()
    before = ends.shift(1)
    return ((ends / before - 1) * 100)[before > 0].tail(most)


def volatility(daily: pd.Series, days: int = 20) -> pd.Series:
    """How much it has been moving, as a yearly %, over the last two years."""
    return (daily.tail(2 * YEAR + days).pct_change().rolling(days).std() * YEAR ** .5 * 100).dropna()


def neighbours(prices: pd.DataFrame, name: str, days: int = 60) -> pd.Series:
    """How closely every other market's days match this one's, strongest link first."""
    links = signals.return_correlation(prices, days)
    return links[name].drop(name).dropna().sort_values(key=abs, ascending=False) if name in links else pd.Series(dtype=float)


def headlines(news: pd.DataFrame, words: list[str]) -> pd.DataFrame:
    return news if news.empty else news[[signals.mentions(h, words) > 0 for h in news["headline"]]]


def sentence(name: str, f: dict, z: float) -> str:
    """The state of the market in plain words."""
    where = "at its highest close in a year" if f["from_high"] > -0.005 else "at its lowest close in a year" if f["last"] <= f["low"] else \
        f"{abs(f['from_high']):.0f}% below its one-year high" if f["from_high"] <= -1 else "within 1% of its one-year high"
    size = "" if pd.isna(z) else " The latest move was much bigger than normal." if abs(z) >= 2 else " The latest move was bigger than normal." if abs(z) >= 1.5 else " The latest move was nothing unusual."
    ratio = f["vol"] / f["usual_vol"] if f["usual_vol"] else 1
    pace = " It's been jumpier than usual lately." if ratio > 1.2 else " It's been calmer than usual lately." if ratio < 0.8 else ""
    return f"{name} is {where}.{size}{pace}"
