"""The new momentum weights: no peeking, no cliff, and no single day can set off a signal."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import simple, weights


def series(r) -> pd.Series:
    return pd.Series(100 * np.exp(np.cumsum(r)), pd.bdate_range("1994-01-03", periods=len(r)))


def noise(days=1500, seed=0, size=.01):
    return np.random.default_rng(seed).normal(0, size, days)


def test_it_never_uses_the_future():
    p = series(noise())
    changed = p.copy()
    changed.iloc[1000:] *= np.linspace(1, 3, 500)
    assert weights.strength(p).iloc[:1000].equals(weights.strength(changed).iloc[:1000])


def test_weights_build_up_then_fade():
    w = weights.weights(2000)
    assert w[0] == 0 and w.argmax() == 35 and (np.diff(w[:36]) > 0).all() and (np.diff(w[35:]) < 0).all() and w[-1] < 1e-6


def test_strength_matches_doing_it_by_hand():
    p = series(noise(700, 4))
    r, k = weights.capped(p), 600
    w = weights.weights(k)                                       # the 600 moves up to that close
    by_hand = (r.to_numpy()[k:0:-1] * w).sum() / (r.iloc[k - 251:k + 1].std() * np.sqrt((w ** 2).sum()))
    s = weights.strength(p)
    assert s.iloc[k] == pytest.approx(by_hand) and s.first_valid_index() == simple.strength(p).first_valid_index()


def test_one_means_a_normal_move_like_the_old_rule():
    spread = np.concatenate([weights.strength(series(noise(3000, k))).dropna().to_numpy()[::50] for k in range(60)])
    assert abs(spread.mean()) < .1 and spread.std() == pytest.approx(1, abs=.1)


def test_a_jump_is_capped_and_cant_raise_its_own_limit():
    r = noise(800, 2)
    r[500] = .5
    c = weights.capped(series(r))
    assert c.iloc[500] == pytest.approx(4 * np.std(r[249:500][-252:], ddof=1), rel=.01) and c.iloc[499] == pytest.approx(r[499])


def test_one_day_cant_set_off_a_signal_on_its_own():
    flat = np.tile([.01, -.01], 500)                             # goes nowhere, so the jump is all there is
    flat[600] = .5
    p = series(flat)
    assert weights.strength(p).iloc[600:].max() < simple.LINE < simple.strength(p).iloc[600:].max()


def test_an_old_day_leaving_cant_move_it():
    r = np.tile([.001, -.001], 600)
    r[500] = .004
    old, new = simple.strength(series(r)), weights.strength(series(r))
    gone = 500 + simple.LOOKBACK
    assert abs(old.iloc[gone] - old.iloc[gone - 2]) > 5 * abs(new.iloc[gone] - new.iloc[gone - 2])


def test_noise_fails_and_a_real_trend_passes():
    way = np.repeat(np.random.default_rng(9).choice([-1, 1], 10), 500)
    trending = {str(k): series(way * .002 + noise(5000, k)) for k in range(4)}
    assert simple.passed(weights.run(trending, sets=200)) and not simple.passed(weights.run({str(k): series(noise(2500, k)) for k in range(4)}, sets=200))


def test_the_old_rule_still_gives_its_stored_result():
    from terminal import feeds
    import json
    stored = json.loads((feeds.DATA / "simple_test.json").read_text())["build"]
    again = simple.run(feeds.simple_prices(), sets=0)
    assert again["trades"] == stored["trades"] and again["total"] == pytest.approx(stored["total"])


def test_the_stored_result_is_what_the_page_says():
    import json
    from terminal import feeds
    new, old = (json.loads((feeds.DATA / f"{name}_test.json").read_text())["build"] for name in ("weights", "simple"))
    again = weights.run(feeds.simple_prices(), sets=0)
    assert again["trades"] == new["trades"] == 115 and again["total"] == pytest.approx(new["total"]) and new["to"] <= "2014-12-31"
    assert not simple.passed(new) and new["fake"] > new["total"] and all(o["total"] < old["total"] for o in new["others"]) and len(new["others"]) == 9
