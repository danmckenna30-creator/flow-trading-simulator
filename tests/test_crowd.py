"""Riding the crowd: the signal, every way of getting off, and no peeking."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import crowd as c
from algo_lab.periods import Locked
from terminal import feeds

FLAT, CALM = np.ones(120), np.full(120, 3.0)


def path(*moves):
    """A price from (days, daily move) pairs, starting at 100."""
    return 100 * np.cumprod(np.r_[1, np.concatenate([np.full(n, 1 + m) for n, m in moves])])


def test_each_way_gets_off_when_it_should():
    price = path((20, .01), (70, -.03))
    crowd = np.r_[np.full(6, 4.0), np.full(85, 1.9)]                          # halves on day 6
    off = c.exits(price, crowd)
    assert off[c.LEAVES] == 7 and off[c.TIME] == 10                          # seen on day 6, out on day 7
    assert off[c.SLIPS] == 25                                                # 10% down is four falls of 3%, seen on day 24
    assert off[c.NEVER] == 90


def test_dans_example_makes_54_percent():
    price = np.array([100, 120, 120, 140, 140, 180, 180, 200.0])             # each level twice, as orders fill a day later
    made, _ = c.in_and_out(price, np.ones(8), 0)
    assert made == pytest.approx(120 / 100 - 1 + 180 / 140 - 1)              # 20% and then 28.6%, on the same stake each time


def test_in_and_out_stops_for_good_after_a_slip():
    price = path((3, .02), (10, -.04), (40, .05))
    made, day = c.in_and_out(price, FLAT[:len(price)], 0)
    assert day < 10 and made < 0


def test_riding_and_betting_against_are_mirror_images():
    price = path((21, .01), (80, 0))
    r = c.ride(price, FLAT[:len(price)], CALM[:len(price)], "big")
    up = (price[21] / 100 - 1) * 100
    assert r[c.NOW] == pytest.approx(-up - 0.2 - 100 * c.BORROW["big"] * 21 / 252)
    assert r[c.NEVER] == pytest.approx(up - 0.2)
    assert r[c.SLICES] == pytest.approx(np.mean([r[c.LEAVES], r[c.SLIPS], r[c.TIME]]))


def test_only_the_gain_over_similar_shares_counts():
    price = path((90, .01))
    r = c.ride(price, price / 100, CALM[:len(price)], "big")
    assert r[c.NEVER] == pytest.approx(-0.2) and r[c.TIME] == pytest.approx(-0.2)


def market(seed=0, days=400, shares=30):
    rng = np.random.default_rng(seed)
    d, s = pd.bdate_range("2012-01-02", periods=days), [f"S{k}" for k in range(shares)]
    close = pd.DataFrame(50 * np.exp(np.cumsum(rng.normal(0, .012, (days, shares)), axis=0)), d, s)
    volume = pd.DataFrame(rng.lognormal(13, .2, (days, shares)), d, s)
    off = volume * rng.uniform(.28, .32, (days, shares))
    return close, volume, off, pd.DataFrame(False, d, s), pd.Series(["A"] * shares, s)


def find(*args):
    return c.signals(*args, args[0].notna())


def test_similar_shares_leave_out_future_members():
    r = pd.DataFrame({"In": [.01, .01], "Also in": [.03, .03], "Joins later": [.50, .50]})
    allowed = pd.DataFrame({"In": [True, True], "Also in": [True, True], "Joins later": [False, True]})
    other = c.similar(r, pd.Series("A", r.columns), allowed)
    assert other["In"].tolist() == pytest.approx([.02, .18]) and other["Joins later"].iloc[0] == pytest.approx(.02)


def test_signal_needs_a_climb_no_news_and_small_investors():
    close, volume, off, news, group = market()
    spike = slice(380, 400)
    close.iloc[380:, 0] *= np.cumprod(np.full(20, 1.02))
    calm = find(close, volume, off, news, group)
    assert calm["big"].iloc[-1, 0] and calm["quiet"].iloc[-1, 0] and not calm["crowd"].iloc[-1, 0]
    both, small = volume.copy(), volume.copy()
    both.iloc[395:, 0] *= 4
    small.iloc[395:, 0] += off.iloc[395:, 0] * 3
    more = off.copy()
    more.iloc[395:, 0] *= 4
    assert not find(close, both, more * 0.9, news, group)["crowd"].iloc[-1, 0]         # busy everywhere
    assert find(close, small, more, news, group)["crowd"].iloc[-1, 0]                       # only the small investors
    news.iloc[spike, 0] = True
    assert not find(close, small, more, news, group)["quiet"].iloc[-1, 0]


def test_signal_never_uses_the_future():
    close, volume, off, news, group = market(1)
    whole, part = find(close, volume, off, news, group), find(*(x.iloc[:300] for x in (close, volume, off, news)), group)
    for k in part:
        pd.testing.assert_frame_equal(whole[k].iloc[:300], part[k])


def test_news_counts_late_filings_but_only_once_they_are_made():
    days = pd.bdate_range("2024-01-01", periods=30)
    filed = pd.DataFrame({"A": c.filing_days(days, [days[12]])}, days)
    moves = pd.DataFrame({"A": 1.0}, days)
    known = lambda window: c.on_news(moves, filed, window)[:, 0]
    assert known(21)[11] == 0                                                # nobody knows about it yet
    assert known(21)[12] == 5 and known(21)[13] == 6 and known(21)[20] == 6  # days 8 to 12, and then day 13 as well
    assert known(3)[12] == 3 and known(3)[14] == 2 and known(1)[13] == 1 and known(1)[14] == 0
    assert c.filing_days(days, ["2024-01-06"]).nonzero()[0].tolist() == [5]  # filed on a Saturday


def test_a_filing_tomorrow_cannot_change_today():
    close, volume, off, filed, group = market(2)
    later = filed.copy()
    later.iloc[301:] = True
    for window in (1, 3, 21):
        a, b = (c.signals(close, volume, off, f, group, close.notna(), window=window)["quiet"].iloc[:301] for f in (filed, later))
        pd.testing.assert_frame_equal(a, b)


def test_a_shorter_wait_spots_a_crowd_sooner():
    close, volume, off, filed, group = market(3)
    close.iloc[350:, 0] *= np.cumprod(np.full(50, 1.03))
    volume.iloc[350:, 0] += off.iloc[350:, 0] * 4
    off.iloc[350:, 0] *= 5
    first = {}
    for window in (1, 5, 21):
        s = c.signals(close, volume, off, filed, group, close.notna(), window=window)
        first[window] = np.flatnonzero((s["big"] & s["quiet"] & s["crowd"]).iloc[340:, 0].to_numpy())[0] + 340
    assert first[1] <= 352 and first[1] <= first[5] < first[21]


def test_a_share_waits_before_riding_again():
    fire = pd.DataFrame({"A": [True] * 200, "B": [False] * 200})
    assert c.starts(fire, fire | True) == [(0, 0), (84, 0), (168, 0)]
    assert c.starts(fire, fire & False) == []


def rides(edge, seed=0, n=400):
    rng = np.random.default_rng(seed)
    when = pd.Series(pd.to_datetime(rng.choice(pd.bdate_range("2011-06-01", "2019-06-30"), n)))
    return pd.DataFrame({"start": when, "ends": when + pd.Timedelta(days=120), "size": rng.choice(["big", "smaller"], n), "x": rng.normal(edge, 8, n)})


def test_scoring_finds_an_edge_and_ignores_noise():
    pool = rides(0, 99, 5000)
    assert c.passed(c.summary(rides(2), pool, "x"))
    assert np.mean([c.passed(c.summary(rides(0, s), pool, "x")) for s in range(20)]) <= 0.15


def test_later_years_are_locked():
    t = rides(0)
    assert c.stretch(t, "early")["ends"].max() <= c.EARLY_END
    for name in ("middle", "final"):
        with pytest.raises(Locked):
            c.stretch(t, name)


def test_collecting_reads_files_and_follows_renamed_companies():
    from scripts.collect_crowd import read_day, ticker_now
    day = read_day("Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market\n20210127|GME|10|0|250|Q\n20210127|BRK/B|1|0|40.5|N\n3")
    assert day.to_dict() == {"GME": 250, "BRK/B": 40.5} and read_day("").empty
    assert ticker_now("FB", {"tickers": ["META"]}) == "META" and ticker_now("BRK.B", {"tickers": ["BRK-B", "BRK-A"]}) == "BRK-B"
    assert ticker_now("GONE", {"tickers": []}) is None and ticker_now("GONE", None) is None


def test_company_lists_are_usable():
    lists = pd.read_csv(feeds.DATA / "share_lists.csv")
    count = lists.groupby(["size", "year"]).size()
    assert count["big"].between(495, 510).all() and count["smaller"].between(340, 405).all()
    assert not lists.duplicated(["year", "size", "ticker"]).any()


def test_search_allows_for_how_many_versions_were_tried():
    ways = lambda t, rng, edge: t.assign(**{w: rng.normal(edge, 8, len(t)) for w in c.WAYS})
    rng = np.random.default_rng(3)
    pool = ways(rides(0, 50, 20000), rng, 0)
    noise = {(k, 0, 0): ways(rides(0, k, 500), rng, 0) for k in range(12)}
    dull = c.search(noise, pool, worlds=100)
    assert dull["tried"] == 60 and not dull["passed"] and dull["lucky"] > 1.5             # luck alone looks good after 60 tries
    assert c.search(noise | {(99, 0, 0): ways(rides(0, 99, 500), rng, 2)}, pool, worlds=100)["passed"]
