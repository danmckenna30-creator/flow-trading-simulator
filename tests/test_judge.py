"""The crowd game: fair scoring, no sealed years, and live crowds that are never rewritten."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import crowd, judge, running
from scripts import update_crowd as daily
from terminal import feeds


def test_profit_and_right():
    assert judge.profit(judge.RIDE, 5, "big") == pytest.approx(4.8) and judge.profit(judge.SKIP, 5, "big") == 0
    assert judge.profit(judge.AGAINST, -5, "smaller") == pytest.approx(5 - 0.4 - 2 * 21 / 252)
    assert judge.right(judge.RIDE, 1) and not judge.right(judge.AGAINST, 1) and judge.right(judge.SKIP, 1) is None


def test_always_betting_against_is_not_skill():
    won = [True] * 43 + [False] * 57
    assert judge.needed([judge.AGAINST] * 100, won) is None                      # 57 right, but there's nothing to shuffle
    calls = [judge.RIDE] * 50 + [judge.AGAINST] * 50
    bar = judge.needed(calls, won)
    rng = np.random.default_rng(0)
    lucky = [sum((c == judge.RIDE) == w for c, w in zip(calls, rng.permutation(won))) for _ in range(20000)]
    assert np.mean(np.array(lucky) >= bar) < 0.05 <= np.mean(np.array(lucky) >= bar - 2)


def test_scores_add_up():
    calls = [{"call": c, "sure": "Very", "why": judge.REASONS[0], "result": r, "size": "big"}
             for c, r in ((judge.RIDE, 10), (judge.AGAINST, -10), (judge.SKIP, -20), (judge.RIDE, -5))]
    s = judge.scores(calls)
    assert (s["shown"], s["made"], s["right"]) == (4, 3, 2)
    assert s["computer"] == pytest.approx((10 - 10 - 20 - 5) / 4 - 0.2) and s["both"] == pytest.approx((9.8 - 5.2) / 4)
    assert s["running"]["profit"].iloc[-1] == pytest.approx(4 * s["you"]) and s["by_why"][0]["calls"] == 3


def test_practice_cases_are_fair():
    cases = feeds.crowd_cases()
    assert len(cases) == 300 and max(c["day"] for c in cases) <= "2019-12-31"
    for c in cases:
        assert len(c["price"]) == len(c["similar"]) == judge.BEFORE + judge.AHEAD + 2 and len(c["crowd"]) == judge.BEFORE + 1
        assert c["price"][judge.BEFORE] == 100
        a, b = judge.BEFORE + 1, judge.BEFORE + 1 + judge.AHEAD
        assert c["result"] == pytest.approx((c["price"][b] / c["price"][a] - c["similar"][b] / c["similar"][a]) * 100, abs=0.02)


def live_case(after):
    days = [str(d.date()) for d in pd.bdate_range("2026-10-01", periods=judge.BEFORE + 1 + after)]
    price = [100.0] * (judge.BEFORE + 1) + [100 * 1.01 ** k for k in range(1, after + 1)]
    return {"ticker": "A", "day": days[judge.BEFORE], "days": days, "start": judge.BEFORE, "price": price, "similar": [100.0] * len(days), "size": "big"}


def test_live_calls_start_after_they_are_made_and_finish_in_a_month():
    c = live_case(40)
    made = c["days"][judge.BEFORE + 2]
    r = judge.live_result(c, made)
    assert r["status"] == "Done" and r["result"] == pytest.approx((1.01 ** 21 - 1) * 100)
    assert judge.live_result(live_case(10), made)["status"] == "Open"
    assert judge.live_result(live_case(2), made)["status"] == "Waiting for the next close"
    assert judge.can_call(c, c["days"][judge.BEFORE + 2]) and not judge.can_call(c, c["days"][judge.BEFORE + 3])


def test_following_adds_days_and_never_changes_old_ones():
    index = pd.bdate_range("2026-10-01", periods=80)
    close = pd.DataFrame({"A": 50 * 1.01 ** np.arange(80), "B": 20.0}, index)
    other = np.ones((80, 2))
    c = live_case(0)
    before = {k: list(c[k]) for k in ("days", "price", "similar")}
    daily.follow([c], {"close": close}, other)
    assert len(c["days"]) == 80 and all(c[k][:judge.BEFORE + 1] == v for k, v in before.items())
    assert c["price"][-1] == pytest.approx(100 * 1.01 ** 19, abs=0.02)
    again = list(c["price"])
    daily.follow([c], {"close": close}, other)
    assert c["price"] == again


def test_each_crowd_is_written_down_once():
    index = pd.bdate_range("2026-09-01", periods=90)
    data = {"close": pd.DataFrame({"A": np.linspace(50, 60, 90)}, index), "size": pd.DataFrame("big", index, ["A"]),
            "sector": pd.Series({"A": "Energy"}), "name": {"A": "A Company"}}
    book, other, multiple = [], np.ones((90, 1)), np.ones((90, 1))
    for day in (85, 85, 87):
        daily.add(book, [(day, 0)], data, other, multiple)
    assert len(book) == 1 and book[0]["name"] == "A Company" and book[0]["days"][-1] == str(index[85].date()) == book[0]["day"]
    daily.add(best := [], [(85, 0)], data, other, multiple, frozen=index[85])
    assert best == []


def test_the_live_crowd_book_counts_open_and_closed():
    assert running.crowd_book([])["closed"] == 0 and running.crowd_book([live_case(0)])["open"] == 0
    rising = running.crowd_book([live_case(5)])
    assert rising["open"] == 1 and rising["profit"] == pytest.approx((1.01 ** 4 - 1) * 100 - 0.2)
    crash = live_case(5)
    crash["price"] += [60.0, 59.0, 58.0]
    crash["similar"] += [100.0] * 3
    done = running.crowd_book([crash])
    assert done["closed"] == 1 and done["profit"] < -40


def test_the_game_signal_is_an_early_one():
    assert judge.SIGNAL == {"window": 5, "climb": 1.0, "crowd": 3.0} and daily.BEST == {"window": 21, "climb": 0.0, "crowd": 3.0}
    assert crowd.MONTH == judge.AHEAD == 21
