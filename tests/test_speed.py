"""How long news takes to get into the price: it finds slow news when it's there, and says on the day when it isn't."""
import json

import numpy as np
import pandas as pd
import pytest

from algo_lab import speed
from terminal import feeds


def companies(slow: float, n=60, days=2500, seed=0) -> dict[str, pd.Series]:
    """Each has a 10% news day about every 100 days. slow is how much more of it arrives evenly over the next 20."""
    rng, index, out = np.random.default_rng(seed), pd.bdate_range("2017-01-02", periods=days), {}
    market = rng.normal(0, .01, days)
    for k in range(n):
        r = market + rng.normal(0, .01, days)
        for i in np.flatnonzero(rng.random(days) < .01):
            way = rng.choice([-1, 1])
            r[i] += way * .1
            r[i + 1:i + 21] += way * slow / 20
        out[f"C{k}"] = pd.Series(100 * np.exp(np.cumsum(r)), index)
    return out


def test_it_finds_slow_news_and_how_slow():
    got = speed.measure(companies(.05), {f"C{k}": 20 for k in range(60)}, "2026-12-31")
    g = got["groups"]["US, well covered"]
    assert g["slow"] and g["days"] == 20 and g["first"] == pytest.approx(10, abs=.5) and g["curve"][-1] == pytest.approx(5, abs=1)
    assert all(c["days"] in (0, *speed.AFTER) for c in got["companies"].values())


def test_news_that_is_in_on_the_day():
    got = speed.measure(companies(0), {}, "2026-12-31")
    assert got["groups"]["US, less covered"]["slow"] is False and {c["days"] for c in got["companies"].values()} == {0}


def test_when_companies_really_differ_their_own_record_counts():
    same = speed.news_days(speed.against_market(companies(.05, seed=3)))
    fast, slow = companies(0, 30, seed=4), {f"S{k[1:]}": p for k, p in companies(.3, 30, seed=5).items()}
    apart = speed.news_days(speed.against_market(fast | slow))
    assert speed.spread(apart) < 5 and (speed.spread(same) is None or speed.spread(same) > 20)


def test_errors_count_a_busy_month_once():
    days = pd.Series(pd.to_datetime(["2026-01-05"] * 50 + ["2026-02-05"] * 50))
    x = pd.Series([1.0] * 50 + [-1.0] * 50)
    assert speed.mean_and_error(x, days)[1] == pytest.approx(np.sqrt(2) / 2)               # not 0.1, which is what 100 separate days would give


def test_the_clock():
    speeds = {"groups": {"US, well covered": {"days": 20, "slow": True}}, "companies": {"A": {"days": 40}}}
    now = pd.Timestamp("2026-12-31")
    a = speed.clock("A", 12, ["2026-12-01", 1], 1, speeds, now)
    assert a["since"] == 22 and a["days"] == 40 and not a["done"] and a["with"]
    b = speed.clock("B", 12, ["2026-12-01", -1], 1, speeds, now)
    assert b["days"] == 20 and b["done"] and not b["with"]
    assert speed.clock("C.L", None, None, 1, speeds, now) == {"days": 0, "since": None, "with": None, "done": True, "group": "UK, less covered"}


def test_the_stored_speeds():
    got = feeds.speeds()
    assert set(got["groups"]) == {f"{c}, {w} covered" for c in ("UK", "US") for w in ("well", "less")} and len(got["companies"]) > 900 and json.dumps(got)
    for g in got["groups"].values():
        (older, e1), (newer, e2) = g["older"], g["newer"]
        assert g["news"] > 1000 and len(g["curve"]) == len(speed.AFTER) and (g["slow"] or g["days"] == 0)
        assert not g["slow"] or (older >= speed.OLDER * e1 - .02 and newer >= speed.NEWER * e2 - .02)
