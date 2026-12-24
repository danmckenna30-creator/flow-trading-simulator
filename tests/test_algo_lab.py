import numpy as np
import pandas as pd
import pytest

from algo_lab import gilts, periods, trend
from terminal import feeds


def curve(ten, five=None, start="2010-01-04"):
    index = pd.bdate_range(start, periods=len(ten))
    return pd.DataFrame({"5Y": ten if five is None else five, "10Y": ten}, index=index, dtype=float)


def flat_rate(curve, rate):
    return pd.Series(rate, index=curve.index, dtype=float)


# ── Step 1 ─────────────────────────────────────────────────────────────────

def test_a_bond_is_worth_100_when_its_coupon_matches_the_yield():
    assert gilts.bond_price([1.0, 5.0], [1.0, 5.0]) == pytest.approx([100, 100])
    assert gilts.bond_price(3.95, 4.0) - 100 == pytest.approx(0.05 * 8.18, rel=0.01)     # 5bp x duration


def test_falling_yields_make_money_and_every_part_adds_up():
    c = curve([4.0, 3.9, 4.0, 4.1])
    p = gilts.daily_profit(c, flat_rate(c, 0.5))
    assert p["price"].iloc[0] > 0 > p["price"].iloc[1]
    assert (p["price"] + p["interest"] + p["funding"]).to_numpy() == pytest.approx(p["total"].to_numpy())


def test_when_nothing_moves_you_earn_the_yield_less_borrowing():
    c = curve([4.0] * 6)                                     # Monday to the next Monday
    p = gilts.daily_profit(c, flat_rate(c, 1.0))
    assert p["total"].iloc[0] == pytest.approx(3.0 / 365)
    assert p["total"].iloc[4] == pytest.approx(3 * 3.0 / 365)     # a weekend is three days


def test_an_upward_sloping_curve_pays_a_little_extra():
    flat, steep = curve([4.0] * 3), curve([4.0] * 3, five=[3.0] * 3)
    pay = [gilts.daily_profit(c, flat_rate(c, 1.0))["interest"].iloc[0] for c in (flat, steep)]
    assert pay[1] - pay[0] == pytest.approx(0.2 * 8.18 / 365, rel=0.01)


# ── Step 2 ─────────────────────────────────────────────────────────────────

def test_the_filter_is_the_average_of_the_last_100_daily_moves():
    y = pd.Series(np.random.default_rng(0).normal(0, 0.05, 400).cumsum() + 4)
    by_hand = y.diff().rolling(100).mean() * 100
    assert trend.drift(y).dropna().to_numpy() == pytest.approx(by_hand.dropna().to_numpy())


def test_it_buys_when_yields_fall_and_sells_when_they_rise():
    down = pd.Series(np.linspace(5, 3, 300))
    assert (trend.decide(down) == 1).all() and (trend.decide(-down) == -1).all()


def test_it_never_uses_the_future():
    y = pd.Series(np.random.default_rng(1).normal(0, 0.05, 600).cumsum() + 4)
    known = trend.decide(y.iloc[:400])
    assert trend.decide(y).iloc[:len(known)].equals(known)


def test_noise_scores_about_one_and_a_real_trend_scores_more():
    rng = np.random.default_rng(2)
    noise = rng.normal(0, 0.05, 6000)
    slow_wave = 0.015 * np.sign(np.sin(np.arange(6000) / 200))      # 1.5bp a day, for months at a time
    assert trend.signal_to_noise(pd.Series(noise.cumsum())) == pytest.approx(1, abs=0.2)
    assert trend.signal_to_noise(pd.Series((noise + slow_wave).cumsum())) > 2
    low, high = trend.range_from_noise(pd.Series(np.zeros(3300)), runs=100)
    assert low < 1 < high and trend.range_from_noise(pd.Series(np.zeros(3300)), runs=100) == (low, high)


# ── The locked box ─────────────────────────────────────────────────────────

def test_the_final_test_data_stays_locked():
    history = feeds.gilt_history()
    with pytest.raises(periods.Locked):
        periods.period(history, "final")
    build, tune, final = (periods.period(history, n, unlock=True) for n in ("build", "tune", "final"))
    assert len(build) + len(tune) + len(final) == len(history)
    assert build.index[-1] < tune.index[0] and tune.index[-1] < final.index[0]


def test_stored_history_is_complete_enough_to_backtest():
    y, s = feeds.gilt_history()["10Y"], feeds.sonia_history()
    assert not y.isna().any() and y.index.is_unique and y.index.is_monotonic_increasing
    assert s.index[0] < y.index[0] and not s.isna().any()
