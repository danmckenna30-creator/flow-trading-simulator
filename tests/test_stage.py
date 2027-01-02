"""How wild, how jumpy, and where the move has got to."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import simple, stage


def series(r) -> pd.Series:
    return pd.Series(100 * np.exp(np.cumsum(r)), pd.bdate_range("2023-01-02", periods=len(r)))


def noise(days=700, size=.01, drift=0.0, seed=0):
    return np.random.default_rng(seed).normal(drift, size, days)


def test_wild_and_what_it_says():
    r = noise()
    assert stage.wildness(series(r)) < stage.WILD
    r[-21:] *= 3
    times = stage.wildness(series(r))
    assert times > stage.WILD
    assert stage.warning(times, 1, 2.0) == stage.warning(times, -1, -2.0) == stage.CAREFUL
    assert stage.warning(times, 1, -2.0) == stage.warning(times, -1, 2.0) == stage.warning(times, 1, 0.0) == stage.STAY_OUT
    assert stage.warning(1.49, 1, -2.0) is None and stage.warning(times, 0, 2.0) is None and stage.warning(float("nan"), 1, 1.0) is None


def test_steady_or_jumpy():
    steady = np.tile([.012, -.008], 350)
    got = stage.shape(series(steady), 1)
    assert got == {"word": stage.STEADY, "share": 0.0, "days": 0}
    jumpy = np.tile([.01, -.01], 350)
    jumpy[600] = .3
    got = stage.shape(series(jumpy), 1)
    assert got["word"] == stage.JUMPY and got["days"] == 1 and got["share"] == pytest.approx(1, abs=.05)
    assert stage.shape(series(jumpy), -1) is None and stage.shape(series(jumpy), 0) is None                       # the year is against it, or there's no signal
    against = np.tile([.014, -.006], 350)
    against[600] = -.2
    assert stage.shape(series(against), 1)["share"] < 0 and stage.shape(series(against), 1)["word"] == stage.STEADY


def test_a_jump_cant_hide_itself_and_nothing_uses_the_future():
    r = pd.Series(noise())
    r[500] = .2
    found = stage.jumps(r)
    later = r.copy()
    later[600:] *= 10
    assert found[500] and stage.jumps(later)[:600].equals(found[:600]) and not found[:stage.FEWEST].any()


def test_where_the_move_is():
    r = {"health": simple.BUILDING, "age": 5}
    steady, jumpy = {"word": stage.STEADY}, {"word": stage.JUMPY}
    word = lambda reading, *a: stage.stage(reading, *a)[0]
    assert word(r, steady, None) == stage.EARLY and word(r | {"age": 22}, steady, None) == stage.RIDING and word(r | {"health": simple.SLOWING}, steady, None) == stage.RIDING
    assert word(r, jumpy, None) == stage.LATE and word(r, jumpy, {"done": True}) == stage.LATE and word(r, jumpy, {"done": False}) == stage.RIDING
    assert word(r | {"age": 253}, steady, None) == stage.LATE and word(r | {"health": simple.OUT}, steady, None) == stage.TURNING
    assert word(r | {"health": simple.GONE, "age": 400}, None, None) == word(r | {"health": simple.FLIPPED}, None, None) == stage.OVER
