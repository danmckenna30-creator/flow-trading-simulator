"""The safety limit: it only ever cuts, only when a trade is really big, and the money adds up."""
import json

import numpy as np
import pandas as pd
import pytest

from algo_lab import limit, momentum, simple, steady
from terminal import feeds


def walk(days=1800, seed=0, drift=0.0, size=.01):
    r = np.random.default_rng(seed).normal(drift, size, days)
    return pd.Series(100 * np.exp(np.cumsum(r)), pd.bdate_range("2001-01-01", periods=days))


def wilder(days=1800, seed=0):
    """Climbs, and gets far wilder as it goes, like copper."""
    x = np.random.default_rng(seed).normal(.0015, .008, days) * np.linspace(1, 5, days)
    return pd.Series(100 * np.exp(np.cumsum(x)), pd.bdate_range("2001-01-01", periods=days))


def test_without_a_limit_or_a_holding_cost_it_is_the_old_rule():
    for seed in range(4):
        p = walk(seed=seed)
        s = simple.side(p)
        assert limit.daily(p, s, most=None, hold=0).to_numpy() == pytest.approx(simple.daily(p, simple.trades(p, s.to_numpy())).to_numpy())


def test_it_only_cuts_and_only_to_three_times():
    p = wilder()
    usual, v = simple.normal_month(p), p.to_numpy()
    found = limit.trades(p, simple.side(p))
    assert sum(len(t["cut"]) for t in found) >= 3 and all(not t["cut"] for t in limit.trades(p, simple.side(p), most=None))
    for t in found:
        units = t["size"] / v[t["enter"]]
        for c in t["cut"]:
            assert units * v[c - 1] * usual[c - 1] > 3 * simple.WORTH and p.index[c].month != p.index[c - 1].month
            smaller = 3 * simple.WORTH / usual[c - 1] / v[c]
            assert smaller < units * 1.1                                              # the price can move a little before the cut goes through
            units = smaller


def test_the_money_by_hand():
    p = wilder(seed=3)
    v, usual, days = p.to_numpy(), simple.normal_month(p), p.index
    made = 0.0
    for t in limit.trades(p, simple.side(p)):
        units, cash = t["size"] / v[t["enter"]], -t["side"] * t["size"] - simple.COST * t["size"]
        for i in range(t["enter"] + 1, t["leave"] + 1):
            cash -= limit.CHEAP * units * v[i - 1] * (days[i] - days[i - 1]).days / 365
            if i in t["cut"]:
                new = 3 * simple.WORTH / usual[i - 1] / v[i]
                cash += t["side"] * (units - new) * v[i] - simple.COST * abs(units - new) * v[i]
                units = new
        made += cash + t["side"] * units * v[t["leave"]] - simple.COST * units * v[t["leave"]]
    assert limit.daily(p, simple.side(p)).sum() == pytest.approx(made)


def test_nothing_uses_the_future():
    p = wilder(seed=5)
    later = p.copy()
    later.iloc[1200:] *= np.linspace(1, 2, 600)
    a, b = (limit.daily(x, simple.side(x)).iloc[:1200].to_numpy() for x in (p, later))
    assert a == pytest.approx(b)


def test_noise_fails_and_trends_pass():
    way = np.repeat(np.random.default_rng(9).choice([-1, 1], 8), 500)
    trending = {str(k): pd.Series(100 * np.exp(np.cumsum(way * .0015 + np.random.default_rng(k).normal(0, .01, 4000))), pd.bdate_range("1999-01-04", periods=4000)) for k in range(4)}
    flat = {str(k): walk(4000, 50 + k) for k in range(4)}
    for prices, ok in ((trending, True), (flat, False)):
        got = limit.summary(prices)
        beats = float((limit.random_ones(prices, 200) < got["sharpe"]).mean())
        assert limit.works({"limit": got, "beats": beats, "luck": limit.luck(got["monthly"], 2000)}) is ok


def test_when_the_limit_counts_as_better():
    old = {"fall": -100.0, "total": 1000.0, "sharpe": .5}
    assert limit.better(old, {"fall": -90.0, "total": 900.0, "sharpe": .5})
    for worse in ({"fall": -91.0}, {"total": 899.0}, {"sharpe": .49}):
        assert not limit.better(old, {"fall": -90.0, "total": 900.0, "sharpe": .5} | worse)


def test_made_up_histories():
    prices = {str(k): wilder(1800, k) for k in range(5)}
    h = limit.histories(prices, 200)
    assert h["smaller_fall"] > .6 and 0 < h["kept"] < 1.01 and limit.histories(prices, 50, 2) == limit.histories(prices, 50, 2)
    assert limit.fall([5, -3, -4, 10]) == -7 and limit.fall([-2, 1]) == -2 and steady.sharpe(np.zeros(5)) == 0


def test_the_stored_result_matches_the_rules():
    a, f = json.loads((feeds.DATA / "limit_test.json").read_text()), pd.read_parquet(feeds.DATA / "limit_prices.parquet")
    prices = {m: f[m].dropna() for ms in limit.KINDS.values() for m in ms}
    assert set(prices) == set(f) and f.index[-1] <= momentum.BUILD_END
    for name, most in (("old", None), ("limit", limit.MOST)):
        now = limit.summary(prices, most=most)
        assert [now[k] for k in ("total", "fall", "sharpe", "cuts")] == pytest.approx([a[name][k] for k in ("total", "fall", "sharpe", "cuts")])
    assert a["works"] == limit.works(a) and a["better"] == limit.better(a["old"], a["limit"])
    assert limit.on_a_pot(a["limit"]["total"], a["years"]) == pytest.approx(413, abs=1)


def test_the_final_years_start_with_the_first_signal_it_can_read():
    p = walk(4000, 2).set_axis(pd.bdate_range("2013-01-01", periods=4000))
    cut = limit.final_years(p)
    assert simple.strength(cut).first_valid_index() == cut.index[252] == p.index[p.index >= limit.FINAL_START][0] and cut.index[-1] <= limit.FINAL_END
    assert limit.months({"a": cut})[0] == pd.Period("2015-01")
    found = limit.trades(cut, simple.side(cut))
    assert found and all(cut.index[t["enter"]] > limit.FINAL_START for t in found)


def test_the_final_result_matches_its_prices():
    a, f = json.loads((feeds.DATA / "final_test.json").read_text()), pd.read_parquet(feeds.DATA / "final_prices.parquet")
    assert len(f.columns) == a["count"] == 48 and f.index[-1] <= limit.FINAL_END and not a["works"] and not a["better"]
    for name, most in (("old", None), ("limit", limit.MOST)):
        now = limit.summary({m: f[m].dropna() for m in f}, most=most)
        assert [now[k] for k in ("total", "fall", "sharpe", "cuts")] == pytest.approx([a[name][k] for k in ("total", "fall", "sharpe", "cuts")])
    assert a["works"] == limit.works(a) and a["better"] == limit.better(a["old"], a["limit"])
