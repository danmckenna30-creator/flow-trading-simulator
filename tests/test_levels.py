import numpy as np
import pandas as pd
import pytest

from algo_lab import fund_match, levels
from terminal import feeds


def made_up(mix, noise, weeks=600, seed=0):
    """Markets where we know exactly which funds are trading."""
    rng, parts = np.random.default_rng(seed), []
    for market, (level, size) in {"A": (0.2, 0.1), "B": (-0.1, 0.02), "C": (0.0, 0.3)}.items():
        price = pd.Series(np.cumsum(rng.normal(0, 1, weeks * 5)) + 100, pd.bdate_range("2005-01-03", periods=weeks * 5))
        side = fund_match.sides(price).iloc[::5]
        held = level + size * (side @ np.array(mix) + rng.normal(0, noise, len(side)))
        parts.append(side.assign(held=held, market=market))
    return pd.concat(parts).rename_axis("date").reset_index()


def test_each_type_is_long_above_its_old_price_and_short_below():
    up = pd.Series(np.arange(300.0), pd.bdate_range("2020-01-01", periods=300))
    assert (fund_match.sides(up) == 1).all().all() and (fund_match.sides(-up) == -1).all().all()
    assert fund_match.sides(up).index[0] == up.index[250]


def test_it_recovers_a_mix_we_know():
    truth = [0.1, 0.0, 0.3, 0.6, 0.0]
    found = fund_match.find_mix(made_up(truth, noise=0.3))
    assert found.to_numpy() == pytest.approx(truth, abs=0.06)
    assert found.sum() == pytest.approx(1) and (found >= 0).all()


def test_a_real_link_beats_the_placebo_and_noise_does_not():
    mix = pd.Series([0.2] * 5, fund_match.LOOKBACKS)
    real, noise = made_up([0.2] * 5, 0.5), made_up([0.0] * 5, 1.0)
    assert fund_match.match(real, mix).mean() > np.percentile(fund_match.placebo(real, mix, 200), 99)
    fake = fund_match.placebo(noise, mix, 200)
    assert np.percentile(fake, 0.5) < fund_match.match(noise, mix).mean() < np.percentile(fake, 99.5)


def test_stored_positions_are_complete():
    t = feeds.fund_positions()
    assert t.groupby("market").size().nunique() == 1 and t["market"].nunique() == 7
    assert t["held"].abs().max() < 1 and set(np.unique(t[fund_match.LOOKBACKS])) <= {-1, 0, 1}


# ── The gilt map ───────────────────────────────────────────────────────────

YIELDS = feeds.gilt_history()["10Y"]
MIX = pd.Series([0.1, 0.2, 0.2, 0.2, 0.3], fund_match.LOOKBACKS)


def test_tonights_level_is_the_one_the_fund_uses_tomorrow():
    known = levels.for_next_day(YIELDS).iloc[-2]                        # worked out the night before
    tomorrow = fund_match.sides(-YIELDS).iloc[-1]                       # prices go the opposite way to yields
    for days in fund_match.LOOKBACKS:
        assert tomorrow[days] == np.sign(known[days] - YIELDS.iloc[-1])


def test_the_map_says_who_switches_when_the_yield_crosses():
    m = levels.level_map(YIELDS, MIX)
    assert m["level"].is_monotonic_decreasing and m["share"].sum() == pytest.approx(1)
    assert ((m["holding"] == "Long gilts") == (m["away"] > 0)).all()
    assert levels.balance(m, m["level"].max() + 1) == pytest.approx(-1)      # yields above every level: everyone short
    assert levels.balance(m, m["level"].min() - 1) == pytest.approx(1)
    top = m.index[0]
    jump = levels.balance(m, m["level"].iloc[0] - 1e-6) - levels.balance(m, m["level"].iloc[0] + 1e-6)
    assert jump == pytest.approx(2 * m.loc[top, "share"])


def test_our_guess_is_on_the_same_scale_as_the_real_holdings():
    t = feeds.fund_positions()
    guess = fund_match.holdings(t, MIX)
    early = t["date"] <= fund_match.FIT_END
    for m in ("Gold", "Corn"):
        rows = early & (t["market"] == m)
        assert guess[rows].mean() == pytest.approx(t["held"][rows].mean(), abs=1e-6)
