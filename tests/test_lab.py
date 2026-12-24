"""The lab: fair judging, backtests that match the main pages, and live books that only count from the freeze."""
import json

import numpy as np
import pandas as pd
import pytest

from algo_lab import auction_trade, crowd, lab, momentum, periods, running, trend
from terminal import feeds


def trades(edge, seed=0, n=400, cost=0.1):
    rng = np.random.default_rng(seed)
    days = pd.DatetimeIndex(np.sort(rng.choice(pd.bdate_range("2005-01-03", "2019-12-31"), n)))
    return lab.Result(lab.table(days, rng.normal(edge, 2, n), cost), np.random.default_rng(9).normal(0, 0.1, 300))


def test_a_real_edge_clears_every_check_and_noise_does_not():
    assert lab.passed(lab.checks(lab.judge(trades(0.8), 10), "%"))
    assert np.mean([lab.passed(lab.checks(lab.judge(trades(0.1, s), 1), "%")) for s in range(30)]) <= 0.1


def test_the_bar_gets_harder_with_every_try():
    assert lab.needed(1) == pytest.approx(0.05) and lab.needed(150) < 0.0005
    result = trades(0.3, 3)
    first, last = (lab.checks(lab.judge(result, tries), "%")[3]["ok"] for tries in (1, 1000))
    assert first and not last


def test_double_costs_take_twice_as_much():
    r = trades(0.5)
    none, normal, double = (lab.judge(r, 1, c)["average"] for c in lab.COSTS.values())
    assert none - normal == pytest.approx(0.1) and none - double == pytest.approx(0.2)


def test_one_lucky_year_is_caught():
    r = trades(-0.1, 1)
    r.trades.loc[r.trades.index.year == 2008, "gross"] += 8
    j = lab.judge(r, 1)
    found = {c["check"]: c["ok"] for c in lab.checks(j, "%")}
    assert j["best_year"] == 2008 and found["Still makes money after costs"] and not found["Not down to one good year"]


@pytest.fixture(scope="module")
def data():
    return {"gilts": feeds.gilt_history(), "sonia": feeds.sonia_history(), "treasuries": feeds.treasury_history(), "fed_funds": feeds.fed_funds(),
            "auctions": {b: feeds.us_auctions(b) for b in lab.BOND_YEARS}, "rides": feeds.crowd_rides()}


def best(name):
    return {k: s.best for k, s in lab.IDEAS[name].settings.items()}


def test_auctions_match_the_auctions_page(data):
    mine = lab.run("Auctions", data, best("Auctions"))
    theirs = auction_trade.test(data["treasuries"], data["fed_funds"], data["auctions"]["10Y"], sets=5)["trades"]["net"]
    assert lab.net(mine.trades).mean() == pytest.approx(theirs.mean(), abs=0.01) and len(mine.trades) == len(theirs)


def test_trend_matches_the_trend_page(data):
    mine = lab.net(lab.run("Trend", data, best("Trend")).trades).sum()
    theirs = trend.compare(data["gilts"], data["sonia"])[trend.NORMAL]["net"].sum()
    assert mine == pytest.approx(theirs)


def test_crowd_matches_the_crowd_page(data):
    store = json.loads((feeds.DATA / "crowd_test.json").read_text())
    top = store["search"]["best"]
    mine = lab.run("Crowd", data, best("Crowd"))
    assert lab.net(mine.trades).mean() == pytest.approx(top["average"], abs=0.01) and len(mine.trades) == top["rides"]
    old = lab.run("Crowd", data, {"window": 21, "climb": 1.0, "crowd": 2.0, "way": crowd.NOW, "size": lab.BOTH})
    assert lab.net(old.trades).mean() == pytest.approx(store["early"]["ways"][crowd.NOW]["average"], abs=0.01)


def test_every_setting_runs(data):
    for name in ("Trend", "Auctions", "Crowd"):
        for key, setting in lab.IDEAS[name].settings.items():
            for option in setting.options:
                r = lab.run(name, data, best(name) | {key: option})
                assert len(r.trades) > lab.FEWEST and np.isfinite(r.random).all() and len(r.random) == lab.RANDOM


def test_sealed_years_are_not_in_the_lab(data):
    assert data["rides"]["start"].max() <= crowd.EARLY_END
    days = pd.bdate_range("2000-08-01", "2016-12-30")
    rng = np.random.default_rng(0)
    price = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, .012, len(days)))), days)
    held = pd.Series(rng.normal(0, .1, 900), pd.date_range("1999-06-01", periods=900, freq="W-TUE"))
    months = lab.scored_months({"Gold": (price, held)}, feeds.news_dates())
    assert months["left"].max() <= momentum.BUILD_END
    data = {"commodities": {"Gold": price}, "mix": pd.Series(0.2, [20, 50, 100, 200, 250]), "months": months}
    assert len(lab.run("Levels", data, best("Levels")).trades) and len(lab.run("Momentum", data, best("Momentum")).random) == lab.RANDOM


def test_live_books_start_empty_and_then_count(monkeypatch):
    curve, sonia = feeds.gilt_history(), feeds.sonia_history()
    assert running.trend_book(curve, sonia)["profit"] == 0
    monkeypatch.setattr(running, "FROZEN", periods.TUNE_END)
    later = running.trend_book(curve, sonia)["profit"]
    exam = trend.exam(curve, sonia, "final", unlock=True)[trend.NORMAL]["net"].sum()
    assert later == pytest.approx(exam, abs=0.01)


def test_the_live_versions_are_frozen():
    """If this fails, a rule was changed while it was running. Don't."""
    assert running.FROZEN == pd.Timestamp("2026-12-24")
    assert (trend.LOOKBACK, running.level_test.BIG, running.level_test.AHEAD, momentum.CHASING, momentum.BIG) == (100, 0.30, 5, 60, 0.5)
