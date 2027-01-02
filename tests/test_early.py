"""Getting in earlier: the fast sums match the slow ones, nothing sees the future, and waiting works."""
import json

import numpy as np
import pandas as pd
import pytest

from algo_lab import early, limit, simple, steady
from scripts.run_early import prices
from terminal import feeds


def walk(days=1800, seed=0, drift=0.0, size=None):
    size = np.linspace(.006, .03, days) if size is None else size
    return pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(drift, 1, days) * size + drift)), pd.bdate_range("2001-01-01", periods=days))


def test_the_fast_sums_match_limit():
    for seed in range(3):
        p = walk(seed=seed, drift=.0008)
        months = pd.period_range(p.index[0], p.index[-1], freq="M")
        for rule in early.VERSIONS.values():
            s = early.side(p, *rule)
            for how in ({}, {"most": None, "hold": 0.0}):
                slow = limit.daily(p, s, **how)
                assert early.by_month(p, s[None], months, **how)[0] == pytest.approx(slow.groupby(slow.index.to_period("M")).sum().reindex(months, fill_value=0).to_numpy(), abs=1e-6)


def test_the_old_rule_is_still_the_old_rule():
    p = walk(seed=4)
    assert (early.side(p, *early.VERSIONS["Old rule"]) == simple.side(p).to_numpy()).all() and len(early.VERSIONS) == 12


def test_getting_in_earlier_means_more_trades():
    count = {v: sum((np.diff(early.side(walk(seed=s), *r)) != 0).sum() for s in range(6)) for v, r in early.VERSIONS.items()}
    assert count["Old rule"] < count["Six months"] < count["Three months"] < count["One month"] and count["Old rule"] < count["No line"]


def test_nothing_uses_the_future():
    p = walk(seed=5)
    later = p.copy()
    later.iloc[1200:] *= np.linspace(1, 2, 600)
    for rule in early.VERSIONS.values():
        assert (early.side(p, *rule)[:1200] == early.side(later, *rule)[:1200]).all()


def test_it_waits_for_calm_and_keeps_what_it_has():
    p = walk(3000, 7)
    stormy, seen = early.wild(p), 0
    for name, (look, line) in early.WAYS.items():
        free, calm = early.side(p, look, line, False), early.side(p, look, line, True)
        opened = (np.diff(calm, prepend=0) != 0) & (calm != 0)
        assert not stormy[opened].any()                                    # never opens in a storm
        assert ((calm == free) | (calm == 0)).all() and ((calm == free) | stormy).all()
        seen += (calm != free).sum()
    assert seen > 0


def test_joining_keeps_every_move():
    p = walk(2000, 8)
    a, b = p.iloc[:1100], p.iloc[900:] * 3
    assert early.joined(a, b).to_numpy() == pytest.approx(p.to_numpy()) and early.joined(a, b).index.equals(p.index)


def test_trends_pass_and_noise_fails():
    days = pd.bdate_range("2004-01-01", "2025-12-31")
    def world(strength):
        out = {}
        for k in range(4):
            rng = np.random.default_rng(k)
            way = np.repeat(rng.choice([-1, 1], len(days) // 400 + 1), 400)[:len(days)]
            out[str(k)] = pd.Series(100 * np.exp(np.cumsum(way * strength + rng.normal(0, .01, len(days)))), days)
        return out
    assert early.run(world(.0012), 200, 2000)["passed"] and not early.run(world(0), 200, 2000)["passed"]


def test_the_marks():
    ok = {"winner": "a", "versions": {"a": {"before": {"total": 1}, "since": {"sharpe": .3}}}, "beats": .95, "luck": .049}
    assert early.passed(ok) and not early.passed(ok | {"beats": .94}) and not early.passed(ok | {"luck": .05})
    assert not early.passed(ok | {"versions": {"a": {"before": {"total": 1}, "since": {"sharpe": .29}}}}) and steady.sharpe(np.zeros(3)) == 0


def test_the_stored_result_matches_its_prices():
    a, data = json.loads((feeds.DATA / "early_test.json").read_text()), prices()
    months = limit.months(data)
    made = sum(early.by_month(p, early.side(p, *early.VERSIONS[a["winner"]])[None], months)[0] for p in data.values())
    now, then = early.halves(pd.Series(made, months)), a["versions"][a["winner"]]
    assert all(now[k][x] == pytest.approx(then[k][x]) for k in now for x in now[k]) and a["passed"] == early.passed(a) and len(data) == a["count"] == 48
    assert a["winner"] == max(a["versions"], key=lambda v: a["versions"][v]["all"]["sharpe"])
