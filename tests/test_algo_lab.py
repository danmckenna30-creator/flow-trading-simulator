import numpy as np
import pandas as pd
import pytest

from algo_lab import backtest, gilts, periods, trend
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
    assert len(build) + len(tune) + len(final) == len(history[history.index <= periods.FINAL_END])
    assert build.index[-1] < tune.index[0] and tune.index[-1] < final.index[0]


def test_stored_history_is_complete_enough_to_backtest():
    y, s = feeds.gilt_history()["10Y"], feeds.sonia_history()
    assert not y.isna().any() and y.index.is_unique and y.index.is_monotonic_increasing
    assert s.index[0] < y.index[0] and not s.isna().any()


# ── Step 3 ─────────────────────────────────────────────────────────────────

def calm_then_wild(seed=0):
    rng = np.random.default_rng(seed)
    moves = np.concatenate([rng.normal(0, 0.05, 700), rng.normal(0, 0.10, 300)])
    return pd.Series(moves.cumsum() + 5, index=pd.bdate_range("2005-01-03", periods=1000))


def test_positions_shrink_or_stop_when_it_gets_noisy():
    p = trend.positions(calm_then_wild())
    calm, wild = p.iloc[:200].abs().mean(), p.iloc[-150:].abs().mean()
    assert (p[trend.NORMAL].abs() == 1).all()
    assert wild[trend.SMALLER] == pytest.approx(0.5, abs=0.1) and calm[trend.SMALLER] == pytest.approx(1, abs=0.15)
    assert wild[trend.SIT_OUT] == 0 and calm[trend.SIT_OUT] > 0.4
    assert p.abs().max().max() <= trend.BIGGEST


def test_position_sizes_never_use_the_future():
    y = calm_then_wild()
    known = trend.positions(y.iloc[:800])
    pd.testing.assert_frame_equal(trend.positions(y).iloc[:len(known)], known)


# ── Step 4 ─────────────────────────────────────────────────────────────────

DAYS = pd.bdate_range("2020-01-06", periods=6)          # Monday to the next Monday


def daily(*values):
    return pd.Series(values, index=DAYS, dtype=float)


def test_a_decision_waits_a_day_before_it_trades():
    wanted, profit = daily(0, 1, 1, 1, 1, 1), daily(1, 10, 100, 1000, 10000, 100000)
    r = backtest.run(wanted, profit, daily(*[0.08] * 6), cost_bp=0)
    # Decided on Tuesday's close, traded at Wednesday's close, so Thursday is the first day that counts.
    assert r["net"].tolist() == [0, 0, 0, 1000, 10000, 100000]


def test_every_trade_pays_and_a_flip_pays_twice():
    r = backtest.run(daily(1, 1, -1, -1, 0, 0), daily(*[0.0] * 6), daily(*[0.08] * 6), cost_bp=0.3)
    assert r["traded"].tolist() == [0, 1, 0, 2, 0, 1]
    assert -r["net"].sum() == pytest.approx(4 * 0.3 * 0.08)


def test_profit_equals_cash_plus_positions():
    """Keep the books a second way: a bank balance, and the value of what is held."""
    rng = np.random.default_rng(3)
    index = pd.bdate_range("2020-01-01", periods=300)
    price = pd.Series(100 + rng.normal(0, 0.4, 300).cumsum(), index)
    wanted = pd.Series(rng.choice([-1.0, 0.0, 0.5, 1.0], 300), index)
    r = backtest.run(wanted, price.diff().fillna(0), pd.Series(0.08, index))
    cash = units = 0.0
    for k in range(300):
        target = wanted.iloc[k - 1] if k else 0.0
        cash -= (target - units) * price.iloc[k] + abs(target - units) * backtest.COST_BP * 0.08
        units = target
        assert cash + units * price.iloc[k] == pytest.approx(r["net"].iloc[:k + 1].sum())


def test_scores():
    net = pd.Series([1.0, -3.0, 1.0, 2.0] * 63)
    s = backtest.score(pd.DataFrame({"net": net, "cost": 0.01, "held": 1.0}))
    assert s["years"] == 1 and s["return"] == pytest.approx(63) and s["cost"] == pytest.approx(2.52)
    assert s["worst_fall"] == pytest.approx(-3) and s["ratio"] == pytest.approx(63 / (net.std() * 252 ** 0.5))


def test_every_version_is_compared_over_the_same_days():
    history = periods.period(feeds.gilt_history(), "build")
    r = trend.compare(history, feeds.sonia_history())
    first = r[trend.NORMAL].index
    assert all(x.index.equals(first) for x in r.values()) and first[-1] <= periods.BUILD_END
    assert r[trend.HOLD]["traded"].sum() == 1 and (r[trend.NORMAL]["held"].iloc[2:].abs() == 1).all()
    assert set(r) == {trend.NORMAL, trend.SMALLER, trend.SIT_OUT, trend.HOLD}


# ── Step 5 ─────────────────────────────────────────────────────────────────

def test_an_exam_only_scores_its_own_days_and_changes_nothing_before_it():
    history, sonia = feeds.gilt_history(), feeds.sonia_history()
    mock = trend.exam(history, sonia, "tune")
    days = mock[trend.NORMAL].index
    assert days[0] > periods.BUILD_END and days[-1] <= periods.TUNE_END
    build, seen = trend.compare(periods.period(history, "build"), sonia), trend.compare(periods.known_by(history, "tune"), sonia)
    for n in build:
        pd.testing.assert_frame_equal(seen[n].loc[:periods.BUILD_END], build[n])
    with pytest.raises(periods.Locked):
        trend.exam(history, sonia, "final")


def test_the_best_return_per_risk_goes_through():
    def result(mean, swing):
        net = mean + swing * np.tile([1.0, -1.0], 126)
        return pd.DataFrame({"net": net, "cost": 0.0, "held": 1.0})
    r = {trend.NORMAL: result(0.02, 1.0), trend.SMALLER: result(0.015, 0.5), trend.SIT_OUT: result(0.01, 1.0),
         trend.HOLD: result(9, 1)}
    assert trend.best(r) == trend.SMALLER


def test_passing_takes_both():
    good, hold = {"ratio": 0.9, "return": 8.0, "luck": 6.0}, {"ratio": 0.2}
    assert all(trend.passes(good, hold).values())
    assert not all(trend.passes({**good, "return": 5.0}, hold).values())
    assert not all(trend.passes(good, {"ratio": 1.2}).values())
