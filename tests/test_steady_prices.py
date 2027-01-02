"""The stored prices for the steady risk test: nothing after 2014, and bonds that make what a real one would."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import steady
from scripts.fetch_steady_prices import FROM, bond
from terminal import feeds

DAYS = pd.bdate_range("2010-01-04", periods=253)


def flat(x) -> pd.Series:
    return pd.Series(float(x), DAYS)


def test_a_bond_earns_its_interest_less_borrowing():
    years = (DAYS[-1] - DAYS[0]).days / 365
    grew = lambda p: np.log(p.iloc[-1] / p.iloc[0]) * 100 / years
    assert grew(bond(flat(4), 10, flat(4), 7, flat(1))) == pytest.approx(3, abs=.02)                # 4% in, 1% out, and the yield never moves
    assert grew(bond(flat(4), 10, flat(3.4), 7, flat(1))) == pytest.approx(3 + .2 * 8.18, abs=.05)   # a slope of 0.2 a year, on about 8 years of duration


def test_a_bond_falls_when_its_yield_rises():
    y = flat(4)
    y.iloc[100:] = 5.0
    p = bond(y, 10, y, 7, flat(4))
    assert p.iloc[100] / p.iloc[99] - 1 == pytest.approx(-.078, abs=.002) and p.iloc[99] == pytest.approx(100, abs=.1)


def test_the_stored_prices_stop_before_the_years_being_saved():
    frame = pd.read_parquet(feeds.DATA / "steady_prices.parquet")
    assert frame.index[-1] <= pd.Timestamp("2014-12-31") and frame.index.is_unique and frame.index.is_monotonic_increasing and (frame.index.dayofweek < 5).all()
    assert sorted(frame) == sorted(m for kind in steady.KINDS.values() for m in kind)
    for m in frame:
        p = frame[m].dropna()
        assert len(p) > 3000 and (p > 0).all() and p.index[0] >= pd.Timestamp(FROM.get(m, "2000-01-01"))


def test_the_stored_result_is_what_the_prices_give():
    import json
    stored = json.loads((feeds.DATA / "steady_test.json").read_text())
    frame = pd.read_parquet(feeds.DATA / "steady_prices.parquet")
    again = steady.run({m: frame[m].dropna() for kind in steady.KINDS.values() for m in kind}, sets=0)
    assert again["winner"] == stored["build"]["winner"] == "Both" and not stored["passed"] and not steady.passed(stored["build"])
    for name, v in again["versions"].items():
        assert v["sharpe"] == pytest.approx(stored["build"]["versions"][name]["sharpe"]) and v["total"] == pytest.approx(stored["build"]["versions"][name]["total"])
    assert again["luck"] == pytest.approx(stored["build"]["luck"])
