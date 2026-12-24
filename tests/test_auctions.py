"""The auction test has to find a bump that is there, and not find one that isn't."""
import numpy as np
import pandas as pd

from algo_lab import auctions
from scripts.update_auctions import term
from terminal import feeds

DAYS = pd.bdate_range("2006-01-02", "2020-12-31")
SOLD = DAYS[10::21]


def walk(seed, bump=0.0):
    """Random yields, with an optional peak of `bump` bp on every auction day."""
    y = pd.Series(4 + np.cumsum(np.random.default_rng(seed).normal(0, 0.05, len(DAYS))), DAYS)
    for s in range(10, len(DAYS) - 5, 21):
        y.iloc[s - 4: s + 5] += bump / 100 * (1 - np.abs(np.arange(-4, 5)) / 5)
    return y


def test_a_steady_trend_cancels_out():
    line = pd.Series(np.arange(len(DAYS)) * 0.01, DAYS)
    m = auctions.moves(auctions.windows(line))
    assert np.allclose(m["rise"], 5) and np.allclose(m["fall"], -5) and np.allclose(m["total"], 0)


def test_finds_a_real_bump():
    plain, bumped = (auctions.test(walk(3, b), SOLD, sets=300) for b in (0, 6))
    assert np.isclose(bumped["moves"]["total"] - plain["moves"]["total"], 12)     # 6 up and 6 down
    assert auctions.passed(bumped)
    assert bumped["shape"]["real"].idxmax() == 0


def test_rarely_passes_on_pure_noise():
    results = [auctions.passed(auctions.test(walk(seed), SOLD, sets=200)) for seed in range(40)]
    assert np.mean(results) <= 0.15


def test_fake_dates_keep_their_distance():
    choices = auctions.fake_choices(DAYS, SOLD)
    spots = DAYS.get_indexer(SOLD)
    for s, c in zip(spots, choices):
        assert (DAYS[c].to_period("Q") == DAYS[s].to_period("Q")).all()
        assert np.abs(np.subtract.outer(c, spots)).min() > auctions.DAYS


def test_same_seed_same_answer():
    a, b = (auctions.test(walk(1), SOLD, sets=100, seed=5) for _ in range(2))
    assert a["beats"].equals(b["beats"]) and a["chance_of_nothing"] == b["chance_of_nothing"]


def test_bonds_are_sorted_by_time_left():
    assert term("10-Year") == term("9-Year 10-Month") == term("9-Year 11-Month") == "10Y"
    assert term("29-Year 9-Month") == "30Y" and term("3-Year") is None and term("7-Year") is None


def test_stored_auctions_are_usable():
    days = feeds.us_auctions("10Y")
    assert len(days) > 240 and days.is_unique and days.is_monotonic_increasing
    assert days.isin(feeds.treasury_history().index).all()
    assert np.diff(days.to_numpy()).min() > np.timedelta64(14, "D")      # about one a month
