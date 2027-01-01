"""The big economic releases: when they're due, what came out before, and how markets moved on the day. Plain Python, no Streamlit.

The dates are in data/release_dates.csv, which scripts/update_releases.py keeps up to date from the official calendars.
"""
from __future__ import annotations

import io
import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
import requests

from .feeds import DATA, HEADERS, fred
from .rates import RATES, size

ENOUGH = 8                                                       # past releases needed before saying what a typical day looks like
SINCE = pd.Timestamp("2025-01-01")                               # how far back the stored dates go for every release
ONS = "https://www.ons.gov.uk/{}/data"
BANK = "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=01/Jan/2005&Dateto=now&SeriesCodes={}&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"


@dataclass(frozen=True)
class Number:
    """One published figure, and how to get from the source's series to what's in the headline."""
    label: str
    where: str                                                   # fred, ons or bank
    code: str
    how: str                                                     # level, yearly, monthly, change, or borrowed
    unit: str


@dataclass(frozen=True)
class Release:
    key: str
    name: str
    short: str                                                   # for the front page on a phone
    country: str
    impact: str
    source: str
    measures: str
    higher: str                                                  # what usually happens if it's above what people expected
    lower: str
    watch: str
    numbers: tuple[Number, ...]
    markets: tuple[str, ...]

    @property
    def slug(self) -> str:
        return self.key.replace("_", "-")


US, UK = ("US 2-year", "US 10-year", "S&P 500", "EUR/USD", "Gold"), ("UK 2-year", "UK 10-year", "GBP/USD", "FTSE 100")
CPI = "economy/inflationandpriceindices/timeseries/{}/mm23"
RELEASES = {r.name: r for r in (
    Release("us_jobs", "US jobs report", "US jobs", "US", "High", "US Bureau of Labor Statistics", "How many jobs were added last month, the unemployment rate and pay. Often called non-farm payrolls.",
            "Yields and the dollar usually rise, because the Fed can afford to keep rates high. Shares can go either way: good for profits, bad for rates.",
            "Yields and the dollar usually fall. Shares may like the thought of lower rates, unless it's weak enough to look like a recession.",
            "Revisions to the last two months and hourly pay can matter more than the headline.",
            (Number("Jobs added", "fred", "PAYEMS", "change", "k"), Number("Unemployment rate", "fred", "UNRATE", "level", "%")), US),
    Release("us_cpi", "US inflation (CPI)", "US inflation", "US", "High", "US Bureau of Labor Statistics", "How much prices in shops and for services have risen over a year. Core leaves out food and energy.",
            "Yields and the dollar usually jump, led by the 2-year, and shares and gold usually fall.", "Yields and the dollar usually fall, and shares and gold usually rise.",
            "Core matters more than the headline, and the monthly change matters more than the yearly one.",
            (Number("Core, over a year", "fred", "CPILFENS", "yearly", "%"), Number("Headline, over a year", "fred", "CPIAUCNS", "yearly", "%")), US),
    Release("us_ppi", "US producer prices (PPI)", "US producer prices", "US", "Low", "US Bureau of Labor Statistics", "What businesses charge for what they make, before it reaches shops.",
            "Yields usually edge up, more so if it comes before CPI.", "Yields usually edge down.",
            "Some parts of it, such as air fares and health care, feed into the inflation measure the Fed targets.",
            (Number("Over a year", "fred", "PPIFID", "yearly", "%"),), US),
    Release("us_gdp", "US growth (GDP)", "US growth", "US", "Medium", "US Bureau of Economic Analysis", "How fast the economy grew last quarter, as a yearly rate. Each quarter is estimated three times.",
            "Yields usually rise a little, and shares often like it.", "Yields usually fall, and shares can struggle if it looks like a recession.",
            "The first estimate moves markets most. Look past trade and stockpiles to what households and businesses spent.",
            (Number("Growth, yearly rate", "fred", "A191RL1Q225SBEA", "level", "%"),), US),
    Release("us_pce", "US spending and PCE inflation", "US PCE inflation", "US", "Medium", "US Bureau of Economic Analysis", "What households earned and spent, and the measure of inflation the Fed's 2% target is set on.",
            "Yields and the dollar usually rise.", "Yields and the dollar usually fall.",
            "It rarely surprises much, because people can work most of it out from CPI and PPI first.",
            (Number("Core PCE, over a year", "fred", "PCEPILFE", "yearly", "%"), Number("Headline, over a year", "fred", "PCEPI", "yearly", "%")), US),
    Release("us_retail", "US retail sales", "US retail sales", "US", "Medium", "US Census Bureau", "How much was spent in shops, online and in restaurants last month. It isn't adjusted for inflation.",
            "Yields and the dollar usually rise, because shoppers are holding up.", "Yields and the dollar usually fall on worries about a slowdown.",
            "Cars and petrol swing it about, so traders look at the control group, which leaves those out.",
            (Number("Over the month", "fred", "RSAFS", "monthly", "%"),), US),
    Release("fed", "Fed decision", "Fed decision", "US", "High", "Federal Reserve", "The interest rate the Fed sets. Every other meeting comes with forecasts, including where each member sees rates going.",
            "A higher path than expected usually lifts yields and the dollar, led by the 2-year, and hurts shares and gold.", "A lower path usually does the reverse.",
            "The rate itself is rarely a surprise. The statement and the press conference half an hour later are where the moves come from.",
            (Number("Top of the Fed's range", "fred", "DFEDTARU", "level", "%"),), US),
    Release("uk_cpi", "UK inflation (CPI)", "UK inflation", "UK", "High", "Office for National Statistics", "How much prices have risen over a year. Core leaves out energy, food, alcohol and tobacco.",
            "Gilt yields and the pound usually rise, led by the 2-year.", "Gilt yields and the pound usually fall.",
            "Services inflation gets the most attention, because it follows wages.",
            (Number("Headline, over a year", "ons", CPI.format("d7g7"), "level", "%"), Number("Core, over a year", "ons", CPI.format("dko8"), "level", "%")), UK),
    Release("uk_jobs", "UK jobs and pay", "UK jobs and pay", "UK", "Medium", "Office for National Statistics", "Unemployment, and how fast pay is growing.",
            "Faster pay growth usually lifts gilt yields and the pound.", "Slower pay growth or rising unemployment usually does the reverse.",
            "Pay without bonuses is the number to look at. The unemployment figure comes from a survey that has had quality problems.",
            (Number("Pay without bonuses, over a year", "ons", "employmentandlabourmarket/peopleinwork/earningsandworkinghours/timeseries/kai9/lms", "level", "%"),
             Number("Unemployment rate", "ons", "employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms", "level", "%")), UK),
    Release("uk_gdp", "UK growth (GDP)", "UK growth", "UK", "Medium", "Office for National Statistics", "How much the economy grew in a month. It jumps around, so the three-month picture is steadier.",
            "The pound and gilt yields usually edge up.", "The pound and gilt yields usually edge down.",
            "One-offs such as strikes, weather and bank holidays can move a single month.",
            (Number("Over the month", "ons", "economy/grossdomesticproductgdp/timeseries/ecy2/mgdp", "monthly", "%"),), UK),
    Release("uk_retail", "UK retail sales", "UK retail sales", "UK", "Low", "Office for National Statistics", "How much was bought in shops and online, after inflation.",
            "The pound usually edges up.", "The pound usually edges down.", "Weather and the timing of Black Friday and Easter move it a lot.",
            (Number("Over the month", "ons", "businessindustryandtrade/retailindustry/timeseries/j5ec/drsi", "level", "%"),), UK),
    Release("uk_borrowing", "UK government borrowing", "UK borrowing", "UK", "Low", "Office for National Statistics", "How much more the government spent than it took in last month.",
            "More borrowing than expected means more gilts to sell, so long gilt yields can rise.", "Less borrowing can help long gilts.",
            "January usually shows a surplus because of tax bills, so compare it with the same month last year.",
            (Number("Borrowed in the month", "ons", "economy/governmentpublicsectorandtaxes/publicsectorfinance/timeseries/j5ii/pusf", "borrowed", "bn"),), ("UK 10-year", "UK 30-year", "UK 10s30s", "GBP/USD")),
    Release("boe", "Bank of England decision", "Bank of England", "UK", "High", "Bank of England", "Bank Rate, and how each of the nine members voted. Every other meeting comes with new forecasts.",
            "A higher path than expected usually lifts gilt yields and the pound, led by the 2-year.", "A lower path usually does the reverse.",
            "The vote split is often the surprise. One more member voting for a change can move the 2-year on its own.",
            (Number("Bank Rate", "bank", "IUDBEDR", "level", "%"),), UK),
    Release("ecb", "ECB decision", "ECB decision", "Euro area", "High", "European Central Bank", "The interest rate banks earn on deposits at the European Central Bank.",
            "A higher path than expected usually lifts the euro and European yields.", "A lower path usually does the reverse, and can narrow the gap between Italian and German yields.",
            "The press conference starts half an hour after the decision, and often moves markets more.",
            (Number("Deposit rate", "fred", "ECBDFR", "level", "%"),), ("EUR/USD", "GBP/USD", "UK 10-year", "US 10-year")),
)}
BY_KEY = {r.key: r for r in RELEASES.values()}
SLUGS = {r.slug: r for r in RELEASES.values()}


# ── Dates ──────────────────────────────────────────────────────────────────

def dates() -> pd.DataFrame:
    """Every stored date, oldest first: key, at (UTC) and period."""
    frame = pd.read_csv(DATA / "release_dates.csv", keep_default_na=False)
    frame["at"] = pd.to_datetime(frame["at"], utc=True)
    return frame[frame["release"].isin(BY_KEY)].rename(columns={"release": "key"}).reset_index(drop=True)


def checked() -> dict:
    return json.loads((DATA / "release_check.json").read_text(encoding="utf-8"))


def coming(frame: pd.DataFrame, now: pd.Timestamp, days: int = 14, key: str = "") -> pd.DataFrame:
    """What's due. Something out earlier today stays, so it can be looked at."""
    start = now.tz_convert("Europe/London").normalize()
    rows = frame[(frame["at"] >= start) & (frame["at"] < start + pd.Timedelta(days=days))]
    return rows[rows["key"] == key] if key else rows


def when(at: pd.Timestamp) -> str:
    """UK time, such as 1:30pm."""
    t = at.tz_convert("Europe/London")
    return f"{t.hour % 12 or 12}{f':{t.minute:02d}' if t.minute else ''}{'am' if t.hour < 12 else 'pm'}"


def day(at: pd.Timestamp, now: pd.Timestamp) -> str:
    """Today, Tomorrow, or Fri 8 Jan."""
    t, n = (x.tz_convert("Europe/London").normalize() for x in (at, now))
    away = round((t - n) / pd.Timedelta(days=1))
    return {0: "Today", 1: "Tomorrow"}.get(away, f"{t:%a} {t.day} {t:%b}")


def covers(r: Release, period: str) -> str:
    """The month or quarter it's about. The UK jobs one is named after the month it's published, so that's left out."""
    return "" if r.key == "uk_jobs" else period


# ── Results ────────────────────────────────────────────────────────────────

def worked_out(s: pd.Series, how: str) -> pd.Series:
    """From the source's series to the number in the headline."""
    s = s.dropna()
    if how == "yearly":
        before = s.copy()                                        # matched by date, because a month can be missing
        before.index = before.index + pd.DateOffset(years=1)
        return ((s / before.reindex(s.index) - 1) * 100).dropna()
    if how == "monthly":
        return (s / _month_before(s) - 1).mul(100).dropna()
    if how == "change":
        return (s - _month_before(s)).dropna()
    return -s / 1000 if how == "borrowed" else s                 # the source shows borrowing as a minus, in millions


def _month_before(s: pd.Series) -> pd.Series:
    before = s.copy()
    before.index = before.index + pd.DateOffset(months=1)
    return before.reindex(s.index)


def read_ons(reply: dict) -> pd.Series:
    rows = reply.get("months") or reply.get("quarters") or []
    return pd.Series([float(r["value"]) for r in rows if r["value"]], pd.to_datetime([r["date"].title() for r in rows if r["value"]], format="%Y %b"))


def read_bank(text: str) -> pd.Series:
    frame = pd.read_csv(io.StringIO(text))
    return pd.Series(pd.to_numeric(frame.iloc[:, 1], errors="coerce").to_numpy(), pd.to_datetime(frame.iloc[:, 0], format="%d %b %Y")).dropna()


def results(n: Number) -> pd.Series:
    """Every published figure, by the month it's about. Older ones are as revised since, not as first published."""
    if n.where == "fred":
        raw = fred([n.code])[n.code]
    else:
        reply = requests.get((ONS if n.where == "ons" else BANK).format(n.code), timeout=25, headers=HEADERS)
        reply.raise_for_status()
        raw = read_ons(reply.json()) if n.where == "ons" else read_bank(reply.text)
    out = worked_out(raw, n.how)
    if out.empty:
        raise ValueError("no figures")
    return out


def figure(n: Number, x: float) -> str:
    if n.unit == "k":
        return f"{x:+,.0f}k"
    if n.unit == "bn":
        return f"£{x:.1f}bn" if x >= 0 else f"-£{-x:.1f}bn"
    return f"{x:.2f}%" if n.code in ("DFEDTARU", "IUDBEDR", "ECBDFR") else f"{x:.1f}%".replace("-0.0%", "0.0%")


def is_rate(n: Number) -> bool:
    """A rate that's set, and so has a value every day."""
    return n.code in ("DFEDTARU", "IUDBEDR", "ECBDFR")


def about(r: Release, s: pd.Series) -> str:
    """What the newest figure is for."""
    at = s.index[-1]
    if is_rate(r.numbers[0]):
        return "now"
    return f"for Q{at.quarter} {at.year}" if r.key == "us_gdp" else f"for {at:%B %Y}"


# ── How markets moved on the day ───────────────────────────────────────────

def moves(name: str, s: pd.Series) -> pd.Series:
    """Each day's move: basis points for a yield, % for anything else."""
    return (s.diff() * size(RATES[name].unit) if name in RATES else s.pct_change() * 100).dropna()


def said(name: str, x: float, sign: bool = True) -> str:
    if pd.isna(x):
        return "–"
    text = f"{x:+.1f}" if sign else f"{abs(x):.1f}"
    return text.replace("-0.0", "0.0").replace("+0.0", "0.0") + ("bp" if name in RATES else "%")


def past(frame: pd.DataFrame, key: str, now: pd.Timestamp) -> pd.DatetimeIndex:
    """The days it came out, where it came out."""
    at = frame.loc[(frame["key"] == key) & (frame["at"] < now) & (frame["at"] >= SINCE.tz_localize("UTC")), "at"]
    return pd.DatetimeIndex(at.dt.tz_convert("Europe/London").dt.tz_localize(None).dt.normalize())


def reaction(days: pd.DatetimeIndex, lines: dict[str, pd.Series]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(how big a move each market usually has on the day against other days, and the moves on each day, newest first)"""
    sizes, each = [], {}
    for name, s in lines.items():
        m = moves(name, s)
        m = m[m.index >= SINCE]
        on = m[m.index.isin(days)]
        each[name] = on
        if len(on) >= ENOUGH:
            other = m[~m.index.isin(days)].abs().mean()
            sizes.append({"name": name, "on": on.abs().mean(), "other": other, "times": on.abs().mean() / other if other else np.nan, "n": len(on)})
    return pd.DataFrame(sizes), pd.DataFrame(each).sort_index(ascending=False)


def verdict(sizes: pd.DataFrame) -> str:
    """The market it shifts most, in a sentence."""
    if sizes.empty:
        return ""
    top = sizes.loc[sizes["times"].idxmax()]
    if top["times"] < 1.2:
        return "Since 2025, none of these has moved much more than on any other day."
    return f"Since 2025 the {top['name']} has reacted most, moving {said(top['name'], top['on'], sign=False)} on a typical release day against {said(top['name'], top['other'], sign=False)} on others."
