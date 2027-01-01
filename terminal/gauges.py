"""The front page dropdown: a short list of measures, each with what it tells you. Plain Python, no Streamlit.

Kept short on purpose. A new one has to answer a question none of the others do, and be free to show on a public page.
The junk bond spread on FRED isn't: it's ICE's, and they don't allow it to be republished.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

YEARS = 2


@dataclass(frozen=True)
class Gauge:
    name: str
    unit: str                              # "%", "bp" or "" for an index
    means: str
    source: str
    fred: str = ""                         # its code on FRED, if it isn't made from the gilt and Treasury yields
    line: str = ""                         # what to call that line


GAUGES = {g.name: g for g in (
    Gauge("2s10s", "bp", "The 10-year yield minus the 2-year. The 2-year follows what the central bank is expected to do. The 10-year adds growth, inflation and government "
          "borrowing. It widens when the long end is the worry, and narrows when rate rises are.", "Bank of England, Federal Reserve"),
    Gauge("10s30s", "bp", "The 30-year yield minus the 10-year. Rate decisions matter less out here, so a rise often means worry about government borrowing or inflation "
          "far ahead.", "Bank of England, Federal Reserve"),
    Gauge("10-year yields", "%", "What the government pays to borrow for ten years. Mortgages, company debt and share prices all take their cue from it.", "Bank of England, Federal Reserve"),
    Gauge("UK minus US 10-year", "bp", "How much more the UK pays than the US. A rise means gilts are doing worse than Treasuries, so the pressure is on the UK and not everywhere.",
          "Bank of England, Federal Reserve"),
    Gauge("US real yield", "%", "What a 10-year Treasury pays after expected inflation. Gold pays nothing, so a higher real yield usually makes it harder to hold.",
          "Federal Reserve, from FRED", "DFII10", "10-year"),
    Gauge("US expected inflation", "%", "The average inflation bond prices imply for the next ten years. The Fed aims for 2% on a slightly different measure, so well above that means doubt "
          "it'll get there.", "St. Louis Fed, from FRED", "T10YIE", "10-year"),
    Gauge("US credit conditions", "", "The Chicago Fed's weekly score for how hard it is to borrow. Zero is the average since 1971, and higher is tighter. Lenders getting nervous shows up here.",
          "Chicago Fed, from FRED", "NFCICREDIT", "Score"),
)}
FIRST = "2s10s"


def lines(g: Gauge, uk: pd.DataFrame, us: pd.DataFrame, extra: pd.Series | None = None) -> dict[str, pd.Series]:
    """The last two years of each line, each up to its own newest day. Empty if there's nothing to show."""
    if g.fred:
        out = {g.line: extra} if extra is not None else {}
    elif g.name == "10-year yields":
        out = {"UK": uk["10Y"], "US": us["10Y"]}
    elif g.name == "UK minus US 10-year":
        out = {"UK minus US": (uk["10Y"] - us["10Y"]) * 100}                    # only days both were published
    else:
        near, far = {"2s10s": ("2Y", "10Y"), "10s30s": ("10Y", "30Y")}[g.name]
        out = {k: (c[far] - c[near]) * 100 for k, c in (("UK", uk), ("US", us))}
    out = {k: s.dropna() for k, s in out.items()}
    return {k: s[s.index > s.index[-1] - pd.DateOffset(years=YEARS)] for k, s in out.items() if len(s)}


def number(g: Gauge, x: float) -> str:
    text = f"{x:.0f}bp" if g.unit == "bp" else f"{x:.2f}{g.unit}"
    return text.replace("-0bp", "0bp") if text == "-0bp" else text


def heading(g: Gauge, got: dict[str, pd.Series]) -> str:
    if len(got) == 1:
        return f"{g.name}: {number(g, next(iter(got.values())).iloc[-1])}"
    return f"{g.name}: " + ", ".join(f"{k} {number(g, s.iloc[-1])}" for k, s in got.items())


def place(s: pd.Series) -> str:
    """Where the newest number sits in the two years."""
    below, above = (s < s.iloc[-1]).mean(), (s > s.iloc[-1]).mean()
    if below >= 0.8:
        return f"high, above its level on {below:.0%} of days in the past two years"
    if above >= 0.8:
        return f"low, below its level on {above:.0%} of days in the past two years"
    return "in the middle of its range for the past two years"


def reading(got: dict[str, pd.Series]) -> str:
    """Whether each one is high or low, and the day it's from."""
    day = lambda s: f"{s.index[-1].day} {s.index[-1]:%B}"
    if len(got) == 1:
        s = next(iter(got.values()))
        return f"On {day(s)} it was {place(s)}."
    return " ".join(f"The {k} is {place(s)} ({day(s)})." for k, s in got.items())


def pages(g: Gauge) -> list[str]:
    """The lines in it that have their own page."""
    return {"10-year yields": ["UK 10-year", "US 10-year"], "2s10s": ["UK 2s10s", "US 2s10s"], "10s30s": ["UK 10s30s", "US 10s30s"]}.get(g.name, [g.name])
