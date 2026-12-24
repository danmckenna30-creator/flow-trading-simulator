import json

import numpy as np
import pandas as pd
import pytest

from algo_lab import level_test as lt
from algo_lab.fund_match import LOOKBACKS
from algo_lab.periods import Locked
from terminal import feeds

MIX = pd.Series([0.12, 0.23, 0.20, 0.13, 0.32], LOOKBACKS)


def market(push, seed, days=3600):
    """A random price where, after funds are forced to switch, it drifts their way for five days."""
    rng, move = np.random.default_rng(seed), 0.01
    price, side, todo = [100.0], None, np.zeros(days + 10)
    for t in range(1, days):
        price.append(price[-1] * (1 + move * (rng.standard_normal() + todo[t])))
        if t >= max(LOOKBACKS):
            now = np.array([np.sign(price[t] - price[t - n]) for n in LOOKBACKS])
            if side is not None:
                todo[t + 1:t + 6] += push * ((now - side) / 2 @ MIX.to_numpy())
            side = now
    return pd.Series(price, pd.bdate_range("2001-01-01", periods=days))


def test_forced_trading_adds_up_the_money_that_switches():
    p = market(0, 1)
    s = lt.switches(p)
    day = s.abs().sum(axis=1).idxmax()
    t = p.index.get_loc(day)
    for n in LOOKBACKS:
        before, after = np.sign(p.iloc[t - 1] - p.iloc[t - 1 - n]), np.sign(p.iloc[t] - p.iloc[t - n])
        assert s.loc[day, n] == (after - before) / 2
    assert lt.days_that_matter(p, MIX).loc[day, "money"] == pytest.approx(s.loc[day] @ MIX)


def test_the_day_of_the_switch_never_counts():
    p = market(0, 2)
    d = lt.days_that_matter(p, MIX)
    t = p.index.get_loc(d.index[1000])
    before = p.pct_change().iloc[t - 60:t].std()
    assert d["after"].iloc[1000] == pytest.approx((p.iloc[t + 5] / p.iloc[t] - 1) / before)


def test_it_finds_a_push_when_there_is_one_and_nothing_when_there_is_not():
    real = lt.run({k: market(0.8, k) for k in range(6)}, MIX, "build", fakes=100)
    none = lt.run({k: market(0.0, k) for k in range(6)}, MIX, "build", fakes=100)
    assert real["ways"][lt.WEIGHTED]["beats"] > 0.97 and real["ways"][lt.WEIGHTED]["real"] > 0.3
    assert 0.02 < none["ways"][lt.WEIGHTED]["beats"] < 0.98


def test_the_last_years_stay_locked():
    p = {"A": market(0, 3, 6000)}
    with pytest.raises(Locked):
        lt.run(p, MIX, "final", fakes=2)
    build = lt.stretch(p["A"], "build")
    assert build.index[-1] <= lt.BUILD_END < lt.stretch(p["A"], "mock").index[0]


def test_percent_and_normal_moves_agree_on_direction():
    d = lt.days_that_matter(market(1.5, 5), MIX)
    assert (np.sign(d["after"]) == np.sign(d["percent"])).all()
    assert lt.kept_going(d, "percent")[lt.WEIGHTED] > 0


def test_stored_results_say_what_the_page_needs():
    test = json.loads((feeds.DATA / "levels_test.json").read_text(encoding="utf-8"))
    assert {"build", "mock"} <= set(test) and "final" not in test      # the locked years have not been run
    for r in test.values():
        assert set(r["ways"]) == set(lt.WAYS) and all(0 <= w["beats"] <= 1 for w in r["ways"].values())


def test_chance_of_nothing_is_small_only_when_there_is_a_push():
    push, none = (pd.concat([lt.days_that_matter(market(p, k), MIX) for k in range(6)]) for p in (1.5, 0.0))
    assert lt.chance_of_nothing(push) < 0.02 < lt.chance_of_nothing(none) < 0.98
