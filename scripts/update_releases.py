"""Keep the dates of the big economic releases, from the official calendars, in data/release_dates.csv.

Runs each Monday from .github/workflows/releases.yml. A source that answers replaces its own future dates, because they can change. Past dates
are kept, so the app can show how markets moved each time. If a source doesn't answer, its dates stay as they were.
"""
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "data" / "release_dates.csv"
NEW_YORK, LONDON, FRANKFURT = "America/New_York", "Europe/London", "Europe/Berlin"
MONTHS = "January February March April May June July August September October November December".split()
MONTH = "|".join(MONTHS)
ONS = {"uk_cpi": r"Consumer price inflation, UK: (.+)", "uk_jobs": r"UK Labour Market:? (.+)", "uk_gdp": r"GDP monthly estimate, UK: (.+)",
       "uk_retail": r"Retail sales[;,] Great Britain[:,;] (.+)", "uk_borrowing": r"Public sector finances, UK: (.+)"}
BLS = {"us_jobs": "Employment Situation", "us_cpi": "Consumer Price Index", "us_ppi": "Producer Price Index"}


def get(url: str) -> str:
    r = requests.get(url, timeout=40, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.content.decode("utf-8-sig", "replace")


def words(page: str) -> str:
    page = re.sub(r"<(script|style).*?</\1>", "", page, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def at(text: str, zone: str) -> pd.Timestamp:
    return pd.Timestamp(text).tz_localize(zone).tz_convert("UTC")


# ── One reader for each calendar. Each gives (release, when, period) ──

def ons(page: str) -> list[tuple]:
    """The Office for National Statistics. Its times are already UTC."""
    out = []
    for r in json.loads(page).get("releases") or []:
        d = r["description"]
        for name, pattern in ONS.items():
            m = re.fullmatch(pattern, d["title"].strip(), flags=re.I)
            if m and "time series" not in d["title"].lower() and not d.get("cancelled"):
                out.append((name, pd.Timestamp(d["release_date"]), m[1]))
    return out


def bea(calendar: str) -> list[tuple]:
    """The Bureau of Economic Analysis: GDP and the Fed's preferred inflation measure."""
    out = []
    for event in calendar.replace("\r", "").replace("\n ", "").split("BEGIN:VEVENT")[1:]:
        when, what = re.search(r"DTSTART[^:]*:(\d{8}T\d{6}Z)", event), re.search(r"SUMMARY:(.*)", event)
        if not when or not what:
            continue
        title = what[1].replace("\\,", ",").strip()
        quarter = re.search(r"(\d)\w\w quarter (?:and Year )?(\d{4})", title, flags=re.I)
        if m := re.fullmatch(r"Personal Income and Outlays, (.+)", title):
            out.append(("us_pce", pd.Timestamp(when[1]), m[1]))
        elif re.match(r"(GDP \(|Gross Domestic Product,)", title) and quarter:
            stage = re.search(r"(Advance|Second|Third|Initial|Updated)", title)
            out.append(("us_gdp", pd.Timestamp(when[1]), f"Q{quarter[1]} {quarter[2]}" + (f", {stage[1].lower()} estimate" if stage else "")))
    return out


def bls(calendar: str) -> list[tuple]:
    """The Bureau of Labor Statistics: jobs, CPI and PPI. It often refuses programs, and then the stored dates stay."""
    out = []
    for event in calendar.replace("\r", "").replace("\n ", "").split("BEGIN:VEVENT")[1:]:
        when, what = re.search(r"DTSTART[^:]*:(\d{8}T\d{4})", event), re.search(r"SUMMARY:(.*)", event)
        for name, title in BLS.items():
            if when and what and re.match(rf"{title}( for (.+))?$", what[1].strip()):
                out.append((name, at(when[1], NEW_YORK), (re.match(rf"{title} for (.+)", what[1].strip()) or ["", ""])[1]))
    return out


def census(page: str) -> list[tuple]:
    found = re.findall(rf"Advance Monthly Sales for Retail and Food Services ((?:{MONTH}) \d+, \d{{4}}) (\d+:\d\d [AP]M) ((?:{MONTH}) \d{{4}})", words(page))
    return [("us_retail", at(f"{day} {time}", NEW_YORK), period) for day, time, period in found]


def fed(page: str) -> list[tuple]:
    """Two-day meetings. The decision comes on the second day, at 2pm in Washington."""
    out, short = [], {m[:3]: m for m in MONTHS}
    for year, body in re.findall(r"(\d{4}) FOMC Meetings(.*?)(?=\d{4} FOMC Meetings|$)", words(page)):
        for first, second, end in re.findall(rf"\b({MONTH}|[A-Z][a-z]{{2}})(?:/({MONTH}|[A-Z][a-z]{{2}}))? \d+-(\d+)(?!\d)(?!, \d{{4}})", body):       # a footnote gives a date in another year
            month = short.get((second or first)[:3])
            if month:
                out.append(("fed", at(f"{end} {month} {year} 14:00", NEW_YORK), ""))
    return out


def boe(page: str) -> list[tuple]:
    """Only the confirmed year."""
    m = re.search(r"Monetary Policy Committee (\d{4}) confirmed dates(.*?)(?:provisional dates|$)", words(page))
    return [("boe", at(f"{day} {m[1]} 12:00", LONDON), "") for day in re.findall(rf"Thursday (\d+ (?:{MONTH}))", m[2])] if m else []


def ecb(page: str) -> list[tuple]:
    days = re.findall(r"(\d\d)/(\d\d)/(\d{4}) Governing Council of the ECB: monetary policy meeting [^/]*?\(Day 2\)", words(page))
    return [("ecb", at(f"{y}-{m}-{d} 14:15", FRANKFURT), "") for d, m, y in days]


def sources(now: pd.Timestamp) -> list[tuple]:
    """(who, its releases, how to fetch and read it)"""
    def all_ons():
        out = []
        for kind in ("published", "upcoming"):
            first = pd.Timestamp("2025-01-01", tz="UTC") if kind == "published" else now.normalize()
            last = now if kind == "published" else now + pd.DateOffset(years=1)
            for start in pd.date_range(first, last, freq="60D"):
                ask = {"release-type": f"type-{kind}", "fromDate": start.date(), "toDate": (start + pd.Timedelta(days=59)).date(), "limit": 1000}
                out += ons(get(f"https://api.beta.ons.gov.uk/v1/search/releases?{urlencode(ask)}"))
        return out

    return [("ONS", list(ONS), all_ons),
            ("BEA", ["us_gdp", "us_pce"], lambda: bea(get("https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics"))),
            ("BLS", list(BLS), lambda: bls(get("https://www.bls.gov/schedule/news_release/bls.ics"))),
            ("Census", ["us_retail"], lambda: census(get("https://www.census.gov/economic-indicators/calendar-listview.html"))),
            ("Fed", ["fed"], lambda: fed(get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"))),
            ("Bank of England", ["boe"], lambda: boe(get("https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates"))),
            ("ECB", ["ecb"], lambda: ecb(get("https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html")))]


def merged(old: pd.DataFrame, new: list[tuple], now: pd.Timestamp) -> pd.DataFrame:
    """Each release that came back gets its new future dates. Anything already past stays."""
    fresh = pd.DataFrame(new, columns=["release", "at", "period"])
    came = set(fresh.loc[fresh["at"] > now, "release"])
    keep = old[(old["at"] <= now) | ~old["release"].isin(came)]
    both = pd.concat([keep, fresh]).assign(day=lambda d: d["at"].dt.tz_convert("UTC").dt.normalize())
    both = both[both["release"].isin(came) | ~both["release"].isin(set(fresh["release"])) | (both["at"] <= now)]
    return both.drop_duplicates(["release", "day"], keep="last").drop(columns="day").sort_values(["at", "release"]).reset_index(drop=True)


def main() -> int:
    now = pd.Timestamp.now(tz="UTC")
    old = pd.read_csv(PATH, keep_default_na=False) if PATH.exists() else pd.DataFrame({"release": [], "at": [], "period": []})
    old["at"] = pd.to_datetime(old["at"], utc=True)
    kept, silent = old, []
    for who, names, fetch in sources(now):
        try:
            got = [x for x in fetch() if x[0] in names]
            if not any(w > now for _, w, _ in got):
                raise ValueError("no future dates")
            kept = merged(kept, got, now)
        except Exception as e:
            silent.append(f"{who} ({type(e).__name__})")
    kept = kept[kept["at"] <= now + pd.DateOffset(years=1)]
    kept.assign(at=kept["at"].dt.strftime("%Y-%m-%dT%H:%MZ")).to_csv(PATH, index=False)
    (ROOT / "data" / "release_check.json").write_text(json.dumps({"checked": now.strftime("%Y-%m-%dT%H:%MZ"), "no_answer": [s.split(" (")[0] for s in silent]}) + "\n")
    print(f"{len(kept)} dates, {int((kept['at'] > now).sum())} still to come. No answer from: {', '.join(silent) or 'nobody'}.")
    return 0 if len(silent) < 4 else 1


if __name__ == "__main__":
    sys.exit(main())
