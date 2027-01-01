"""Things you can tap, the yield pages, and overlaying one line on another."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from terminal import compare, feeds, gauges, live, rates, ui
from terminal.config import IDEA_ASSETS, MARKET_PAGES, SECTORS, TENORS

ROOT = Path(__file__).resolve().parents[1]
DAYS = pd.bdate_range(end="2026-12-29", periods=1600)
R = rates.RATES


def walk(names, seed=0, days=DAYS, size=.01):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(100 * np.cumprod(1 + rng.normal(0, size, (len(days), len(names))), axis=0), days, names)


def curve(seed, days=DAYS):
    return 4 + np.cumsum(pd.DataFrame(np.random.default_rng(seed).normal(0, .04, (len(days), 4)), days, TENORS))


def flat(values, end="2026-12-29"):
    return pd.Series(np.asarray(values, float), pd.bdate_range(end=end, periods=len(values)))


# ── The sums for yields ──

def test_yields_move_in_basis_points():
    r, s = R["UK 10-year"], flat([4.0] * 300 + [4.5, 4.25])
    f = rates.facts(r, s)
    assert f["day"] == pytest.approx(-25) and f["up"][1] == pytest.approx(50) and f["high"] == 4.5 and f["low"] == 4
    assert rates.moved(r, s) == pytest.approx(25) and rates.change(r, -25) == "-25bp" and rates.change(r, -.2) == "+0bp" and rates.level(r, 4.5) == "4.50%"
    assert rates.moved(R["US 2s10s"], flat([20, 35])) == 15 and rates.level(R["US 2s10s"], 35) == "35.0bp"
    assert rates.change(R["US credit conditions"], .031) == "+0.03"                                   # an index isn't in basis points
    two = pd.Series([4.0, 4.5, 4.2], pd.to_datetime(["2024-12-31", "2025-12-31", "2026-12-30"]))
    assert rates.years(r, two).round(6).to_dict() == {2025: 50, 2026: -30}


def test_each_rate_is_built_from_the_right_yields():
    uk, us = curve(1), curve(2)
    at = lambda name: rates.series(R[name], uk, us).iloc[-1]
    assert at("UK 30-year") == uk["30Y"].iloc[-1] and at("US 2s10s") == pytest.approx((us["10Y"] - us["2Y"]).iloc[-1] * 100)
    assert at("UK 10s30s") == pytest.approx((uk["30Y"] - uk["10Y"]).iloc[-1] * 100) and at("UK minus US 10-year") == pytest.approx((uk["10Y"] - us["10Y"]).iloc[-1] * 100)
    assert rates.series(R["UK minus US 10-year"], uk.iloc[:-5], us).index[-1] == DAYS[-6]                # only days both were published
    assert all(r.what and r.about and r.desk and len(r.drivers) == 3 and "{" not in r.about + r.desk + "".join(r.drivers) for r in R.values())
    assert all(re.fullmatch(r"[a-z0-9-]+", s) for s in rates.SLUGS) and len(rates.SLUGS) == len(R)


# ── Overlaying ──

def test_prices_start_level_and_yields_keep_theirs():
    gold, ten = flat(np.linspace(2000, 3000, 400)), flat(np.linspace(4, 5, 400))
    got = compare.together({"Gold": gold, "US 10-year": ten}, "1Y")
    assert got.prices["Gold"].iloc[0] == 0 and got.rates["US 10-year"].iloc[-1] == 5 and got.unit == "%"
    assert got.change["US 10-year"][1].endswith("bp") and got.change["Gold"][1].endswith("%") and not got.held_back
    assert got.prices["Gold"].index[0] == got.rates["US 10-year"].index[0] == got.start


def test_mixed_units_become_changes_in_basis_points():
    got = compare.together({"US 10-year": flat(np.linspace(4, 5, 300)), "US 2s10s": flat(np.linspace(20, 50, 300))}, "All")
    assert got.unit == "bp" and got.rates["US 10-year"].iloc[-1] == pytest.approx(100) and got.rates["US 2s10s"].iloc[-1] == pytest.approx(30)


def test_everything_starts_on_the_first_day_they_share():
    got = compare.together({"Gold": flat(range(100, 600)), "Silver": flat(range(100, 150))}, "1Y")
    assert got.held_back == "Silver" and got.start == pd.bdate_range(end="2026-12-29", periods=50)[0] and got.prices["Gold"].iloc[0] == 0
    assert compare.together({"Gold": flat([1, 2, 3], "2020-01-10"), "Silver": flat([1, 2, 3])}, "All") is None
    late = compare.together({"UK 10-year": flat([4, 4.1, 4.2] * 20, "2026-12-17"), "US 10-year": flat([4, 4.1, 4.2] * 20)}, "1M")
    assert late.rates["US 10-year"].index[-1] > late.rates["UK 10-year"].index[-1]                       # one that's late doesn't cut the other short
    oil = compare.together({"WTI crude": flat([20, -37, 10, 12] + [13] * 30)}, "All")
    assert oil.prices["WTI crude"].notna().all()


def test_links_use_daily_moves_and_not_levels():
    rng = np.random.default_rng(3)
    a, b = rng.normal(0, .01, 400), rng.normal(0, .01, 400)
    up = lambda moves: flat(100 * np.cumprod(1 + moves + .004))                                            # both climb all the way
    assert up(a).corr(up(b)) > .9 and abs(compare.link("Gold", up(a), "Silver", up(b))) < .2
    assert compare.link("Gold", up(a), "Silver", up(a)) == pytest.approx(1) and compare.link("Gold", up(a[:10]), "Silver", up(a[:10])) is None
    assert compare.words(.8) == "Together, closely" and compare.words(-.5) == "Opposite, fairly closely" and compare.words(.1) == "No real link"
    table = pd.DataFrame([[1, .2, -.9], [.2, 1, .5], [-.9, .5, 1]], list("abc"), list("abc"))
    assert compare.pairs(table, 2) == [("a", "c", -.9), ("b", "c", .5)]


# ── Tapping ──

@pytest.fixture
def went(monkeypatch):
    to = []
    monkeypatch.setattr(ui.st, "switch_page", lambda page, query_params: to.append((page, query_params)))
    return to


def test_every_name_goes_to_a_page_that_exists(went):
    for name in [*MARKET_PAGES, *R]:
        ui.open_page(name)
    assert len(went) == len(MARKET_PAGES) + len(R) and len({(p, q["name"]) for p, q in went}) == len(went) and all((ROOT / p).exists() for p, _ in went)
    ui.open_page("Gold|US 10-year")
    assert went[-1] == ("views/compare.py", {"lines": "gold,us-10-year"})
    before = len(went)
    ui.open_page("not a market")
    assert len(went) == before


def test_the_names_used_around_the_app_all_have_pages():
    assert all(ui.has_page(f"{s} sector") for s in SECTORS.values()) and all(ui.has_page(a) for a in IDEA_ASSETS)
    assert all(ui.has_page(n) for g in gauges.GAUGES.values() for n in gauges.pages(g))


def test_lists_are_escaped_and_only_rows_with_a_page_open(monkeypatch):
    sent = []
    monkeypatch.setattr(ui, "_rows", lambda **k: sent.append(k["data"]["html"]) or type("R", (), {"open": None}))
    ui.tap_table([{"": "<b>x</b>", "Now": "1"}, {"": "y", "Now": "2"}], ["S&P 500", None], key="k")
    assert "&lt;b&gt;x" in sent[0] and sent[0].count("data-open") == 1 and "data-open='S&amp;P 500'" in sent[0]
    ui.tap_bars(pd.Series({"Technology": 1.0, "Mystery": -2.0}), key="b", opens=lambda n: f"{n} sector")
    assert sent[1].count("data-open") == 1 and "left:66.7%;width:33.3%" in sent[1] and "left:0.0%;width:66.7%" in sent[1]
    ui.tags(["Gold", "nothing"], key="t")
    assert sent[2].count("data-open") == 1


# ── The pages ──

@pytest.fixture
def world(monkeypatch):
    import streamlit as st
    st.cache_data.clear(), st.cache_resource.clear()
    uk, us, prices = curve(1, DAYS[:-8]), curve(2), walk([n for n in MARKET_PAGES][:15]).tail(500)
    monkeypatch.setattr(live, "rates", lambda: (uk, us, pd.DataFrame(), pd.Series(dtype=float)))
    monkeypatch.setattr(live, "prices", lambda: (prices, {n: "Test" for n in prices}))
    monkeypatch.setattr(live, "fred_line", lambda code: flat(np.linspace(1, 3, 900)))
    monkeypatch.setattr(live, "_prices", lambda: (prices, {}))
    monkeypatch.setattr(live, "market_history", lambda t: walk([t], sum(map(ord, t)))[t])
    monkeypatch.setattr(feeds, "yahoo", lambda t, *a: walk(t))
    drawn = []
    monkeypatch.setattr(ui, "_chart", lambda **k: drawn.append((k["key"], json.loads(k["data"]["fig"]))))
    yield drawn
    st.cache_data.clear(), st.cache_resource.clear()


def visit(page, state=None, **query):
    app = AppTest.from_file(str(ROOT / "views" / page), default_timeout=60)
    for k, v in query.items():
        app.query_params[k] = v
    for k, v in (state or {}).items():
        app.session_state[k] = v
    app.run()
    assert not app.exception, app.exception[0].value
    return app


words = lambda app: " ".join(m.value for m in app.markdown)


@pytest.mark.parametrize("slug", list(rates.SLUGS))
def test_every_yield_opens(slug, world):
    text = words(visit("rate.py", name=slug))
    assert ui.escape(rates.SLUGS[slug].name) in text and "Year by year" in text and "What moves it" in text and "nan" not in text


def test_overlaying_on_a_yield_and_on_a_market(world):
    app = visit("rate.py", name="us-10-year")
    app.multiselect[0].set_value(["Gold", "S&P 500"]).run()
    assert not app.exception
    fig = [f for k, f in world if k == "rate_price"][-1]
    assert [t["name"] for t in fig["data"]] == ["Gold", "S&P 500", "US 10-year (right)"] and fig["data"][2]["yaxis"] == "y2" and fig["layout"]["yaxis2"]["side"] == "right" and fig["layout"]["yaxis2"]["tickmode"] == "auto"
    assert "where the lines cross" in words(app)
    app = visit("rate.py", name="us-10-year")
    app.multiselect[0].set_value(["UK 10-year"]).run()
    fig = [f for k, f in world if k == "rate_price"][-1]
    assert not app.exception and all(t.get("yaxis", "y") == "y" for t in fig["data"]) and "yaxis2" not in fig["layout"]    # two yields share a scale


def test_compare_reads_its_address_and_keeps_it_up_to_date(world):
    app = visit("compare.py", lines="silver,nonsense,uk-2s10s,silver")
    assert app.multiselect[0].value == ["Silver", "UK 2s10s"] and app.query_params["lines"] in ("silver,uk-2s10s", ["silver,uk-2s10s"])
    app.multiselect[0].set_value(["Silver"]).run()
    assert not app.exception and app.multiselect[0].value == ["Silver"] and app.query_params["lines"] in ("silver", ["silver"])
    app.multiselect[0].set_value([]).run()
    assert not app.exception and "Pick two or more" in words(app)


def test_a_line_that_isnt_loading_is_named(world, monkeypatch):
    monkeypatch.setattr(live, "line", lambda n: pd.Series(dtype=float, index=pd.DatetimeIndex([])) if n == "Silver" else walk([n])[n])
    text = words(visit("compare.py", lines="gold,silver"))
    assert "Not loading right now: Silver" in text
