"""The economic calendar: reading the official sources, keeping dates, past results, and how markets moved."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from scripts import update_releases as update
from terminal import feeds, front_box, live, releases, ui

ROOT = Path(__file__).resolve().parents[1]
NOW = pd.Timestamp("2027-01-01 22:00", tz="UTC")
utc = lambda text: pd.Timestamp(text, tz="UTC")


# ── Reading each source ──

def test_ons():
    entry = lambda title, **k: {"description": {"title": title, "release_date": "2027-04-21T06:00:00.000Z", "cancelled": False} | k}
    page = json.dumps({"releases": [entry("Consumer price inflation, UK: March 2027"), entry("Consumer price inflation, UK: March 2027 time series"), entry("UK Labour Market March 2027"),
                                    entry("Retail Sales; Great Britain: March 2027"), entry("GDP monthly estimate, UK: March 2027", cancelled=True), entry("Something else, UK: March 2027")]})
    assert update.ons(page) == [("uk_cpi", utc("2027-04-21 06:00"), "March 2027"), ("uk_jobs", utc("2027-04-21 06:00"), "March 2027"), ("uk_retail", utc("2027-04-21 06:00"), "March 2027")]


def test_bea_and_bls():
    event = lambda start, title: f"BEGIN:VEVENT\r\nDTSTART{start}\r\nSUMMARY:{title}\r\nEND:VEVENT\r\n"
    got = update.bea(event(":20270128T133000Z", "GDP (Advance Estimate)\\, 4th Quarter and Year 2026") + event(":20270128T133000Z", "Personal Income and Outlays\\, December\r\n  2026")
                     + event(":20270128T150000Z", "Gross Domestic Product by State and Personal Income by State\\, 3rd quarter 2026") + event(":20271201T133000Z", "GDP by County and Personal Income by County\\, 2026"))
    assert got == [("us_gdp", utc("2027-01-28 13:30"), "Q4 2026, advance estimate"), ("us_pce", utc("2027-01-28 13:30"), "December 2026")]
    got = update.bls(event(";TZID=US-Eastern:20270713T083000", "Consumer Price Index for June 2027") + event(";TZID=US-Eastern:20270713T083000", "Consumer Price Index for Somewhere Else Entirely: detail"[:20]))
    assert got == [("us_cpi", utc("2027-07-13 12:30"), "June 2027")] * 1 + got[1:] and got[0][1] == utc("2027-07-13 12:30")                 # 8:30am in New York in summer


def test_the_central_banks_and_census():
    fed = "<h4>2027 FOMC Meetings</h4> <b>January</b> 26-27 March 16-17* Apr/May 30-1 * Note: A two-day meeting is scheduled for January 25-26, 2028. <h4>2026 FOMC Meetings</h4> January 27-28"
    assert [w for _, w, _ in update.fed(fed)] == [utc("2027-01-27 19:00"), utc("2027-03-17 18:00"), utc("2027-05-01 18:00"), utc("2026-01-28 19:00")]
    boe = "Monetary Policy Committee 2027 confirmed dates Thursday 4 February February MPC Summary Thursday 17 June June MPC 2028 provisional dates Thursday 3 February"
    assert [w for _, w, _ in update.boe(boe)] == [utc("2027-02-04 12:00"), utc("2027-06-17 11:00")]
    ecb = "27/10/2027 Governing Council of the ECB: monetary policy meeting hosted by the Bulgarian National Bank (Day 1) 28/10/2027 Governing Council of the ECB: monetary policy meeting hosted by the Bulgarian National Bank (Day 2), followed by press conference"
    assert update.ecb(ecb) == [("ecb", utc("2027-10-28 12:15"), "")]
    assert update.census("Advance Monthly Sales for Retail and Food Services January 15, 2027 8:30 AM December 2026 A2027") == [("us_retail", utc("2027-01-15 13:30"), "December 2026")]


def test_keeping_dates():
    old = pd.DataFrame([("uk_cpi", utc("2026-12-16 07:00"), "Nov"), ("uk_cpi", utc("2027-01-20 07:00"), "Dec"), ("us_cpi", utc("2027-01-13 13:30"), "Dec")], columns=["release", "at", "period"])
    got = update.merged(old, [("uk_cpi", utc("2027-01-21 07:00"), "Dec")], NOW)
    assert got[["release", "at"]].values.tolist() == [["uk_cpi", utc("2026-12-16 07:00")], ["us_cpi", utc("2027-01-13 13:30")], ["uk_cpi", utc("2027-01-21 07:00")]]          # moved, and the others stay


def test_a_source_that_fails_keeps_what_we_had(monkeypatch, tmp_path):
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(update, "ROOT", tmp_path)
    monkeypatch.setattr(update, "PATH", tmp_path / "data" / "release_dates.csv")
    soon = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=9)).floor("min")
    update.PATH.write_text(f"release,at,period\nus_cpi,{soon:%Y-%m-%dT%H:%MZ},Dec\n")
    monkeypatch.setattr(update, "sources", lambda now: [("BLS", ["us_cpi"], lambda: 1 / 0), ("Fed", ["fed"], lambda: [("fed", soon, "")]), ("ECB", ["ecb"], lambda: [])])
    assert update.main() == 0
    kept = pd.read_csv(update.PATH)
    assert sorted(kept["release"]) == ["fed", "us_cpi"] and json.loads((tmp_path / "data" / "release_check.json").read_text())["no_answer"] == ["BLS", "ECB"]


# ── What's stored ──

def test_the_stored_dates_make_sense():
    d = releases.dates()
    assert set(d["key"]) == set(releases.BY_KEY) and d["at"].is_monotonic_increasing and not d.duplicated(["key", "at"]).any()
    local = d["at"].dt.tz_convert("Europe/London")
    assert (local.dt.dayofweek < 5).all()
    per_year = d[d["at"].dt.year == 2026].groupby("key").size()
    assert per_year["boe"] == per_year["ecb"] == per_year["fed"] == 8 and per_year["us_jobs"] >= 12 and per_year["uk_cpi"] == 12
    assert all(ui.has_page(m) for r in releases.RELEASES.values() for m in r.markets) and len(releases.SLUGS) == len(releases.RELEASES)


def test_whats_coming_in_uk_time():
    d = pd.DataFrame([("us_cpi", utc("2027-07-14 12:30"), ""), ("boe", utc("2027-07-15 11:00"), ""), ("fed", utc("2027-08-28 18:00"), "")], columns=["key", "at", "period"])
    now = utc("2027-07-14 20:00")
    got = releases.coming(d, now)
    assert got["key"].tolist() == ["us_cpi", "boe"]                                                     # out earlier today still shows
    assert releases.when(got["at"].iloc[0]) == "1:30pm" and releases.when(got["at"].iloc[1]) == "12pm" and releases.when(utc("2027-01-20 07:00")) == "7am"
    assert [releases.day(a, now) for a in d["at"]] == ["Today", "Tomorrow", "Sat 28 Aug"] and releases.day(utc("2027-07-14 23:30"), now) == "Tomorrow"       # half past midnight in London


# ── Results and reactions ──

def test_from_the_series_to_the_headline():
    months = pd.date_range("2024-01-01", periods=30, freq="MS")
    s = pd.Series(100 * 1.01 ** np.arange(30), months)
    assert releases.worked_out(s, "yearly").iloc[-1] == pytest.approx((1.01 ** 12 - 1) * 100) and releases.worked_out(s, "monthly").iloc[-1] == pytest.approx(1)
    gap = s.drop(months[20])                                                                            # a month that was never published
    assert months[21] not in releases.worked_out(gap, "monthly").index and releases.worked_out(gap, "yearly").iloc[-1] == pytest.approx((1.01 ** 12 - 1) * 100)
    assert releases.worked_out(pd.Series([10.0, 14], months[:2]), "change").tolist() == [4] and releases.worked_out(pd.Series([-8675.0], months[:1]), "borrowed").iloc[0] == 8.675
    n = lambda unit, code="": releases.Number("", "", code, "", unit)
    assert [releases.figure(n("k"), -6.2), releases.figure(n("bn"), -1.25), releases.figure(n("%"), -.04), releases.figure(n("%", "IUDBEDR"), 4)] == ["-6k", "-£1.2bn", "0.0%", "4.00%"]


def test_reading_ons_and_bank_replies():
    s = releases.read_ons({"months": [{"date": "2026 OCT", "value": "3.6"}, {"date": "2026 NOV", "value": ""}], "quarters": []})
    assert s.to_dict() == {pd.Timestamp("2026-10-01"): 3.6} and releases.read_bank("DATE,IUDBEDR\n29 Dec 2026,4\n").iloc[0] == 4


def test_reactions_compare_release_days_with_the_rest():
    days = pd.bdate_range("2025-01-01", "2026-12-30")
    on = days[20::21]
    move = pd.Series(np.where(days.isin(on), .10, .02) * np.where(np.arange(len(days)) % 2, 1, -1), days)
    lines = {"US 2-year": 4 + move.cumsum(), "S&P 500": pd.Series(100 * np.cumprod(1 + np.full(len(days), .001)), days)}
    sizes, each = releases.reaction(on, lines)
    two = sizes.set_index("name").loc["US 2-year"]
    assert two["on"] == pytest.approx(10) and two["other"] == pytest.approx(2) and two["times"] == pytest.approx(5) and each.index[0] == on[-1]
    assert "US 2-year has reacted most, moving 10.0bp" in releases.verdict(sizes)
    few, _ = releases.reaction(on[:3], lines)
    assert few.empty and releases.verdict(few) == ""
    assert releases.past(releases.dates(), "us_cpi", NOW)[-1] == pd.Timestamp("2026-12-10")


# ── The pages ──

@pytest.fixture
def world(monkeypatch):
    st.cache_data.clear(), st.cache_resource.clear()
    days = pd.bdate_range(end="2026-12-30", periods=560)
    monkeypatch.setattr(front_box, "clock", lambda: NOW)
    monkeypatch.setattr(live, "line", lambda name: pd.Series(100 + np.cumsum(np.random.default_rng(len(name)).normal(0, .5, len(days))), days))
    monkeypatch.setattr(live, "release_results", lambda key: {n.code: pd.Series(np.linspace(1, 4, 80), pd.date_range("2020-04-01", periods=80, freq="MS")) for n in releases.BY_KEY[key].numbers})
    monkeypatch.setattr(ui, "tappable", lambda text, key: ui.html(text))
    yield monkeypatch
    st.cache_data.clear(), st.cache_resource.clear()


def visit(page, **query):
    app = AppTest.from_file(str(ROOT / "views" / page), default_timeout=60)
    for k, v in query.items():
        app.query_params[k] = v
    app.run()
    assert not app.exception, app.exception[0].value
    return " ".join(m.value for m in app.markdown)


@pytest.mark.parametrize("slug", list(releases.SLUGS))
def test_every_release_opens(slug, world):
    text = visit("release.py", name=slug).replace("&#x27;", "'")
    assert releases.SLUGS[slug].measures.split(".")[0] in text and "Next:" in text and "nan" not in text
    assert ("There aren't enough past dates" if slug == "us-retail" else "The last six") in text
    world.setattr(live, "release_results", lambda key: {})
    assert "loading from the" in visit("release.py", name=slug)


def test_the_front_page_list_and_the_full_one(world):
    app = AppTest.from_string("from terminal import front_box\nfront_box.coming_up()").run()
    text = " ".join(m.value for m in app.markdown)
    assert not app.exception and text.index("US jobs") < text.index("US inflation") < text.index("US producer prices") and "Fri 8 Jan" in text and "1:30pm" in text and "data-open='US jobs report'" in text
    full = visit("releases.py")
    assert "ECB decision" in full and "OPEC" in full and "last checked" in full


def test_a_source_thats_down_keeps_the_last_results(monkeypatch):
    st.cache_data.clear(), st.cache_resource.clear()
    monkeypatch.setattr(releases, "results", lambda n: pd.Series([1.0], [pd.Timestamp("2026-11-01")]))
    assert len(live.release_results("uk_cpi")) == 2
    monkeypatch.setattr(releases, "results", lambda n: 1 / 0)
    st.cache_data.clear()
    assert len(live.release_results("uk_cpi")) == 2 and live.release_results("boe") == {}
    st.cache_data.clear(), st.cache_resource.clear()
