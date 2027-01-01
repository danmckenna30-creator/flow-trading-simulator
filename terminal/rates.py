"""Everything that moves in basis points and has its own page: yields, slopes, and a few US measures. Plain Python, no Streamlit."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

YEAR = 250                                                       # trading days


@dataclass(frozen=True)
class Rate:
    name: str
    group: str
    unit: str                                                    # "%", "bp", or "" for an index
    what: str
    about: str
    drivers: tuple[str, str, str]
    desk: str
    source: str
    of: tuple = ()                                               # where it comes from: (country, tenor) or (country, near, far)
    fred: str = ""                                               # or its code on FRED

    @property
    def slug(self) -> str:
        return self.name.lower().replace(" ", "-")


COUNTRY = {"UK": ("gilt", "the Bank of England", "Bank of England spot yield"), "US": ("Treasury", "the Fed", "Federal Reserve constant-maturity yield")}
TENOR = {
    "2Y": ("It mostly follows what {bank} is expected to do over the next couple of years.",
           ("What {bank} says, and how the next few meetings are priced", "Inflation and wage data", "Jobs and growth data"),
           "When only this end moves, the market is changing its mind about the next few rate decisions."),
    "5Y": ("It covers the next few years of rate decisions and where rates settle after that.",
           ("Where people think {bank} will stop", "Inflation data", "Demand from swaps desks and mortgage hedging"),
           "It's often the part of the curve that moves most when the outlook for rates changes."),
    "10Y": ("It's the benchmark. Mortgages, company debt and share prices all take their cue from it.",
            ("Where interest rates are expected to settle in the long run", "Long-term inflation expectations", "How much the government has to borrow, and who wants to buy it"),
            "A desk asks whether the 2-year moved too. If it did, it's about rates. If it didn't, it's about growth, inflation or borrowing."),
    "30Y": ("The far end. Rate decisions matter less here, and worries about borrowing and inflation matter more.",
            ("Government borrowing plans and auctions", "Pension fund and insurer demand", "Long-term inflation expectations"),
            "When this leads a sell-off, the worry is usually debt or inflation and not the next meeting."),
}
SLOPE = {
    ("2Y", "10Y"): ("2s10s", "The 10-year yield minus the 2-year. The 2-year follows the central bank, and the 10-year adds growth, inflation and borrowing.",
                    ("What {bank} is expected to do, through the 2-year", "Inflation and borrowing worries, through the 10-year", "Auctions and big buyers at the long end"),
                    "Ask which end is moving. A steeper curve because the 2-year fell is a very different story from one because the 10-year rose."),
    ("10Y", "30Y"): ("10s30s", "The 30-year yield minus the 10-year. Rate decisions matter less out here.",
                     ("Government borrowing plans", "Pension fund and insurer demand for very long bonds", "Inflation far ahead"),
                     "A sharp rise often means worry about government debt."),
}


def _all() -> list[Rate]:
    out = []
    for c, (bond, bank, source) in COUNTRY.items():
        say = lambda x: x.format(bank=bank)
        for t, (about, drivers, desk) in TENOR.items():
            out.append(Rate(f"{c} {t[:-1]}-year", f"{c} yields", "%", f"The yield on a {t[:-1]}-year {bond}", say(about), tuple(map(say, drivers)), desk, source, (c, t)))
        for (near, far), (name, about, drivers, desk) in SLOPE.items():
            out.append(Rate(f"{c} {name}", f"{c} yields", "bp", f"{far[:-1]}-year {bond} yield minus the {near[:-1]}-year", about, tuple(map(say, drivers)), desk, source, (c, near, far)))
    return out + [
        Rate("UK minus US 10-year", "Spreads and others", "bp", "How much more a 10-year gilt pays than a 10-year Treasury", "It only uses days both were published.",
             ("UK inflation against US inflation", "What the Bank of England does against the Fed", "UK borrowing news, such as a Budget"),
             "When gilts and Treasuries sell off together, this barely moves. When it jumps, the problem is in the UK.", "Bank of England and Federal Reserve yields. The methods differ slightly"),
        Rate("SONIA", "Spreads and others", "%", "What banks paid to borrow pounds overnight", "It sits just under Bank Rate and steps when the Bank of England moves.",
             ("Bank Rate", "How much cash banks hold at the Bank of England", "Year-end and quarter-end demand for cash"),
             "Sterling swaps settle against it, so it's the starting point for every UK swap price.", "Bank of England, from FRED", fred="IUDSOIA"),
        Rate("US real yield", "Spreads and others", "%", "What a 10-year Treasury pays after expected inflation", "It comes from inflation-linked Treasuries.",
             ("What the Fed is expected to do", "Growth", "Demand for inflation-linked bonds"),
             "Gold pays nothing, so a higher real yield usually makes it harder to hold.", "Federal Reserve, from FRED", fred="DFII10"),
        Rate("US expected inflation", "Spreads and others", "%", "The average inflation bond prices imply for ten years", "It's the ordinary 10-year yield minus the real one, so it also moves when one is easier to trade than the other.",
             ("Oil and petrol prices", "Inflation data", "Whether markets trust the Fed"),
             "If yields rise and this doesn't, the move is about real rates and not inflation.", "St. Louis Fed, from FRED", fred="T10YIE"),
        Rate("US credit conditions", "Spreads and others", "", "The Chicago Fed's weekly score for how hard it is to borrow", "Zero is the average since 1971. Higher is tighter.",
             ("How much extra risky companies pay to borrow", "How willing banks are to lend", "Fear in markets generally"),
             "It's slow, so use it for the background and not for today's trade.", "Chicago Fed, from FRED", fred="NFCICREDIT"),
    ]


RATES = {r.name: r for r in _all()}
SLUGS = {r.slug: r for r in RATES.values()}


def series(r: Rate, uk: pd.DataFrame, us: pd.DataFrame, extra: pd.Series | None = None) -> pd.Series:
    """Every day there is, in the rate's own unit."""
    curve = {"UK": uk, "US": us}
    if r.fred:
        out = extra if extra is not None else pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    elif not r.of:
        out = (uk["10Y"] - us["10Y"]) * 100
    elif len(r.of) == 2:
        out = curve[r.of[0]][r.of[1]]
    else:
        out = (curve[r.of[0]][r.of[2]] - curve[r.of[0]][r.of[1]]) * 100
    return out.dropna()


def size(unit: str) -> int:
    """What turns a change in this unit into basis points. An index stays as it is."""
    return 100 if unit == "%" else 1


def level(r: Rate, x: float) -> str:
    return f"{x:.1f}bp".replace("-0.0bp", "0.0bp") if r.unit == "bp" else f"{x:.2f}{r.unit}"


def change(r: Rate, x: float) -> str:
    """A change, already in basis points."""
    return (f"{x:+.2f}" if not r.unit else f"{x + 0.0:+.0f}bp").replace("-0bp", "+0bp")


def moved(r: Rate, s: pd.Series) -> float:
    return (s.iloc[-1] - s.iloc[0]) * size(r.unit) if len(s) > 1 else np.nan


def facts(r: Rate, s: pd.Series) -> dict:
    year, days = s[s.index > s.index[-1] - pd.DateOffset(years=1)], s.diff().dropna() * size(r.unit)
    recent = days[days.index > s.index[-1] - pd.DateOffset(years=1)]
    low, high, last = year.min(), year.max(), s.iloc[-1]
    usual = days.iloc[-61:-1].std() if len(days) > 20 else np.nan
    return {"last": last, "day": days.iloc[-1], "z": days.iloc[-1] / usual if usual else np.nan, "normal": days.tail(60).std(), "low": low, "high": high, "low_on": year.idxmin(), "high_on": year.idxmax(),
            "place": (last - low) / (high - low) if high > low else np.nan, "average": year.mean(), "up": (recent.idxmax(), recent.max()), "down": (recent.idxmin(), recent.min())}


def years(r: Rate, s: pd.Series, most: int = 12) -> pd.Series:
    """The change in each calendar year. This year is so far. A year is left out if its start isn't there."""
    ends = s.groupby(s.index.year).last()
    return (ends.diff() * size(r.unit)).dropna().tail(most)


def sentence(r: Rate, f: dict) -> str:
    place = f["place"]
    where = "in the middle of its range for the year" if pd.isna(place) or .2 < place < .8 else "near its high for the year" if place >= .8 else "near its low for the year"
    return f"It's {where}." + ("" if pd.isna(f["z"]) else " The latest move was much bigger than normal." if abs(f["z"]) >= 2 else " The latest move was bigger than normal." if abs(f["z"]) >= 1.5 else " The latest move was nothing unusual.")


def links(s: pd.Series, prices: pd.DataFrame, days: int = 60) -> pd.Series:
    """How closely each market's daily % moves match this one's daily changes, strongest first. Only days both were published."""
    out = {}
    for name in prices:
        both = pd.concat([s, prices[name]], axis=1, join="inner").dropna().tail(days + 1)
        if len(both) > 30:
            out[name] = both.iloc[:, 0].diff().corr(both.iloc[:, 1].pct_change())
    return pd.Series(out, dtype=float).dropna().sort_values(key=abs, ascending=False)
