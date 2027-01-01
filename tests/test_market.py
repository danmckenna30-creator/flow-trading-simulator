"""Each market's own page, and the chart box every graph shares."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from terminal import detail, feeds, live, ui
from terminal.config import BY_NAME, INSTRUMENTS, MARKET_PAGES, MARKET_SLUGS

ROOT = Path(__file__).resolve().parents[1]
CODE = [p for folder in ("terminal", "views", "algo_lab") for p in (ROOT / folder).glob("*.py")]


def closes(values, end="2026-12-30"):
    return pd.Series(np.asarray(values, float), pd.bdate_range(end=end, periods=len(values)))


def test_time_frames_start_from_the_close_before():
    daily = closes(range(1000, 2500))
    ytd = detail.since(daily, "YTD")
    assert ytd.index[0] == pd.Timestamp("2025-12-31") and ytd.index[1].year == 2026       # so the year's change includes its first day
    week = detail.since(daily, "1W")
    assert week.index[0] == pd.Timestamp("2026-12-23") and week.index[-1] == daily.index[-1]
    assert len(detail.since(daily, "All")) == 1500 and detail.since(daily.tail(5), "5Y").index[0] == daily.index[-5]
    assert detail.change(closes([100, 90, 110])) == pytest.approx(10)
    assert np.isnan(detail.change(closes([-37, 20])))                                     # US oil in April 2020


def test_one_day_is_the_last_session_only():
    times = pd.date_range("2026-12-29 14:30", periods=78, freq="5min", tz="UTC").append(pd.date_range("2026-12-30 14:30", periods=40, freq="5min", tz="UTC"))
    bars = pd.Series(np.arange(118.0), times)
    today = detail.session(bars, "1D")
    assert len(today) == 40 and today.index[0] == pd.Timestamp("2026-12-30 14:30") and today.index.tz is None
    assert len(detail.session(bars, "1W")) == 118 and detail.session(bars.iloc[:0], "1D").empty
    at, named = detail.day_marks(detail.session(bars, "1W"))
    assert at == [0, 78] and named == ["29 Dec", "30 Dec"]


def test_facts_and_years_are_right():
    daily = closes([100] * 200 + [120] + [90] * 50 + [105])
    f = detail.facts(daily)
    assert (f["high"], f["low"]) == (120, 90) and f["place"] == pytest.approx(0.5) and f["worst_fall"] == pytest.approx(-25)
    assert f["best_day"][1] == pytest.approx(20) and f["worst_day"][1] == pytest.approx(-25)
    two = pd.Series([50.0, 100, 80], pd.to_datetime(["2024-12-31", "2025-12-31", "2026-12-30"]))
    assert detail.years(two).round(6).to_dict() == {2025: 100, 2026: -20}                 # 2024 has no start, so it isn't shown
    assert detail.thin(closes(range(5000))).iloc[-1] == 4999 and len(detail.thin(closes(range(5000)))) <= 1500


def test_every_market_has_an_address_and_words():
    words = json.loads((ROOT / "data" / "markets.json").read_text(encoding="utf-8"))
    assert set(words) == set(MARKET_PAGES) and len(MARKET_SLUGS) == len(MARKET_PAGES) and BY_NAME["S&P 500"].slug == "s-and-p-500"
    assert all(re.fullmatch(r"[a-z0-9-]+", s) for s in MARKET_SLUGS)
    assert all(w["what"] and w["about"] and w["desk"] and len(w["drivers"]) == 3 for w in words.values())


@pytest.fixture
def world(monkeypatch):
    import streamlit as st
    st.cache_data.clear(), st.cache_resource.clear()
    rng = np.random.default_rng(0)
    index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=1500)
    walk = lambda names: pd.DataFrame(100 * np.cumprod(1 + rng.normal(0, .01, (1500, len(names))), axis=0), index, names)
    names, now = [i.name for i in INSTRUMENTS], pd.Timestamp.now(tz="UTC").floor("5min")
    monkeypatch.setattr(feeds, "price_history", lambda *a: (walk(names).tail(500), {n: "Test" for n in names}))
    monkeypatch.setattr(feeds, "yahoo", lambda t, *a: walk(t))
    monkeypatch.setattr(feeds, "intraday", lambda t, period, every: {t[0]: pd.DataFrame({"Close": 100 + np.arange(60.0)}, pd.date_range(end=now, periods=60, freq=every.replace("m", "min")))})
    monkeypatch.setattr(feeds, "speculators", lambda code: pd.Series(np.linspace(-.2, .3, 400), pd.date_range(end=now.tz_localize(None).normalize(), periods=400, freq="7D")))
    yield SimpleNamespace(patch=monkeypatch)
    st.cache_data.clear(), st.cache_resource.clear()


def visit(slug, **state):
    app = AppTest.from_file(str(ROOT / "views" / "market.py"), default_timeout=60)
    app.query_params["name"] = slug
    for k, v in state.items():
        app.session_state[k] = v
    return app.run()


def text(app):
    return " ".join(m.value for m in app.markdown)


@pytest.mark.parametrize("market", MARKET_PAGES.values(), ids=lambda i: i.slug)
def test_every_market_opens(market, world):
    app = visit(market.slug)
    assert not app.exception, app.exception[0].value
    assert ui.escape(market.name) in text(app) and "Year by year" in text(app)
    assert ("Speculators are" in text(app)) == (market.group in ("Energy", "Metals", "Agriculture") and market.name != "Brent crude")


@pytest.mark.parametrize("span", detail.SPANS)
def test_every_time_frame_works_with_and_without_prices_through_the_day(span, world):
    assert not visit("gold", market_span_kept=span).exception
    live._market_minutes.clear()
    world.patch.setattr(feeds, "intraday", lambda *a: {})
    app = visit("gold", market_span_kept=span)
    assert not app.exception and ("Prices through the day aren't loading" in text(app).replace("&#x27;", "'")) == (span in ("1D", "1W", "1M"))


def test_a_market_that_wont_load_says_so_and_a_bad_address_opens_the_first(world):
    assert "S&amp;P 500" in text(visit("<script>"))
    live._market_history.clear(), live._prices.clear(), live._last_good.clear()        # nothing kept from before either
    world.patch.setattr(feeds, "yahoo", lambda *a: pd.DataFrame())
    world.patch.setattr(feeds, "price_history", lambda *a: (pd.DataFrame(), {}))
    app = visit("gold")
    assert not app.exception and "aren't loading" in app.error[0].value


def test_the_table_rows_open_their_market(monkeypatch):
    sent, opened = [], []
    monkeypatch.setattr(ui, "_rows", lambda **k: (sent.append(k["data"]["html"]), SimpleNamespace(open="Gold"))[1])
    monkeypatch.setattr(ui.st, "switch_page", lambda page, query_params: opened.append((page, query_params)))
    prices = pd.DataFrame({"S&P 500": closes(range(100, 200)), "Gold": closes(range(200, 300))})
    ui.market_table(prices, feeds.snapshot(prices), list(prices), {"Gold": "Test"})
    assert "data-open='S&amp;P 500'" in sent[0] and "data-open='Gold'" in sent[0] and opened == [("views/market.py", {"name": "gold"})]


def test_every_graph_goes_through_the_shared_chart_box(monkeypatch):
    assert not [p.name for p in CODE if re.search(r"st\.(plotly_chart|line_chart|bar_chart|area_chart|altair_chart|pyplot)\(", p.read_text(encoding="utf-8"))]
    sent = []
    monkeypatch.setattr(ui, "_chart", lambda **k: sent.append(k))
    ui.chart(ui.lines(closes([1, 2, 3]).to_frame("Price")), 200, key="k", x="Day {}")
    assert sent[0]["height"] == 200 and sent[0]["data"]["x"] == "Day {}" and json.loads(sent[0]["data"]["fig"])["data"][0]["name"] == "Price"


def test_the_chart_box_can_word_every_number_format_the_app_uses():
    """browser/chart.js reads a few number formats. A new one has to be added there first, or the readout falls back to plain."""
    known = re.compile(r"[+]?,?(\.\d+)?[f%]?")
    for path in CODE:
        for how in re.findall(r"%\{+[xyz]:([^{}|]+)\}", path.read_text(encoding="utf-8")):
            assert known.fullmatch(how), (path.name, how)
        if path.parent.name != "algo_lab":
            for how in re.findall(r"ui\.lines\([^\n]*?fmt=\"([^\"]+)\"", path.read_text(encoding="utf-8")):
                assert known.fullmatch(how), (path.name, how)
