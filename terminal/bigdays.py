"""Real days when markets moved a lot, for the "what was going on?" test. Plain Python, no Streamlit.

Shares and the US 10-year together say a lot. They give four stories, and the other markets back them up or don't.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import releases
from .releases import moves, said

MARKETS = ("S&P 500", "VIX", "US 10-year", "EUR/USD", "USD/JPY", "Gold", "Brent crude", "FTSE 100")
STORIES = {
    "Fear": "Shares fall and yields fall. People sell risk and buy government bonds. The VIX jumps, and the yen often rises too.",
    "Higher rates": "Shares fall and yields rise. Something made people expect higher rates, inflation or borrowing, and that hurts shares and bonds together.",
    "Lower rates": "Shares rise and yields fall. People expect easier money, and it isn't because they're scared.",
    "Better growth": "Shares rise and yields rise. The economy looks stronger, or a worry has passed, so people leave bonds for shares.",
}
CLEAR, BIG = .7, 1.8                                            # normal days' moves: both have to be at least this, and one has to be big


def scaled(lines: dict[str, pd.Series]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(each day's move, and the same in normal days), using only the 60 days before to say what's normal."""
    frame = pd.DataFrame({n: moves(n, s) for n, s in lines.items()})
    return frame, frame / frame.rolling(60, min_periods=40).std().shift(1)


def story(shares: float, yields: float) -> str:
    return ("Better growth" if yields > 0 else "Lower rates") if shares > 0 else ("Higher rates" if yields > 0 else "Fear")


def days(lines: dict[str, pd.Series], years: int = 2) -> pd.DataFrame:
    """The days with a clear story: a row each, with every market's move and the story that fits."""
    if not {"S&P 500", "US 10-year"} <= set(lines):
        return pd.DataFrame()
    frame, z = scaled(lines)
    a, b = z["S&P 500"], z["US 10-year"]
    clear = (a.abs() >= CLEAR) & (b.abs() >= CLEAR) & (np.maximum(a.abs(), b.abs()) >= BIG)
    out = frame[clear & (frame.index > frame.index[-1] - pd.DateOffset(years=years))].copy()
    out["story"] = [story(x, y) for x, y in zip(out["S&P 500"], out["US 10-year"])]
    return out


def came_out(day: pd.Timestamp, calendar: pd.DataFrame) -> list[str]:
    """The big releases that day."""
    when = calendar["at"].dt.tz_convert("Europe/London").dt.tz_localize(None).dt.normalize()
    return [releases.BY_KEY[k].name for k in calendar.loc[when == day, "key"]]


def table(row: pd.Series) -> list[dict]:
    return [{"Market": n, "Move": (said(n, row[n]), row[n])} for n in MARKETS if n in row and pd.notna(row[n])]


def prompt(day: pd.Timestamp, row: pd.Series, out: list[str], answer: str) -> str:
    """Only the moves go to the AI. It's told not to guess the news, because it can't know it."""
    listed = "; ".join(f"{x['Market']} {x['Move'][0]}" for x in table(row))
    return f"""You are a senior trader testing a student who wants a sales and trading internship. These are real closing moves on one day:
{listed}. Releases that day: {', '.join(out) or 'none of the major scheduled ones'}.
The student explained the day like this: {answer}
Reply with JSON only: score (whole number 0 to 10), right (one or two sentences), missing (one or two sentences), model_answer (three to
five sentences explaining how the moves fit together). Judge whether the reasoning fits the moves across markets. You do not know what news
there was, so never name any event, speaker or figure that isn't listed above, and say so if the student claims one you can't check."""
