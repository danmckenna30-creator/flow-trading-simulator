"""The nightly list of what the rule says about every company."""
import json

import numpy as np
import pandas as pd
import pytest

from algo_lab import movers, simple
from scripts import update_movers
from terminal import feeds


def path(seed=1, n=900, drift=0.0, end="2026-12-24"):
    r = np.random.default_rng(seed).normal(drift, .015, n)
    return pd.Series(100 * np.exp(np.cumsum(r)), pd.bdate_range(end=end, periods=n))


def test_every_line_matches_the_rule_itself():
    for seed in range(6):
        price = path(seed)
        row = movers.scan(price)
        assert sum(c[0] for c in row["calls"]) == len(simple.LINES)
        for line in simple.LINES:
            side, since = movers.call(row, line)
            real = simple.now(price, "x", line)
            assert side == real["side"] and (since is None or since.lstrip("<") == str(real["since"].date()))
        assert row["year"] == pytest.approx(simple.momentum(price).iloc[-1], abs=.06)


def test_a_wrong_close_is_dropped_and_a_real_jump_is_kept():
    price = path()
    bad = price.copy()
    bad.iloc[-4] *= 1.5                                                # what Yahoo had for London trusts on 21 December 2026
    assert list(movers.tidy(bad).index) == list(price.index.delete(-4)) and len(movers.tidy(price)) == len(price)
    real = price.copy()
    real.iloc[-4:] *= 2.7                                              # good news, and it stays there
    assert len(movers.tidy(real)) == len(price)


def test_prices_that_cant_be_used():
    assert movers.scan(path(n=500)) is None                            # too short
    pence = path()
    pence.iloc[-50:] *= 100
    assert movers.scan(pence) is None                                  # pounds turning into pence
    bought = path()
    bought.iloc[-80:] = 150 + np.tile([0, .1], 40)
    assert movers.scan(bought) is None                                 # stuck at a takeover price


def test_the_two_orders():
    row = lambda year, since, side=1: {"year": year, "pace": 1.0, "usual": 2.0, "calls": [[len(simple.LINES), side, since]]}
    rows = {"A": row(10, "2026-12-01"), "B": row(90, "<2017-12-27"), "C": row(-40, "2026-11-01", -1), "D": row(-60, "2026-10-01", -1)}
    pick = lambda *a: [r["ticker"] for r in movers.picked(rows, .5, 0.0, *a)]
    assert pick(1) == ["B", "A"] and pick(1, True) == ["A", "B"] and pick(-1) == ["D", "C"] and pick(-1, True) == ["C", "D"]
    assert movers.picked(rows, .5, .6, 1)[0]["steam"] == simple.OUT


def test_the_nightly_job(monkeypatch):
    assert update_movers.yahoo_code("BRK.B", "S&P 500") == "BRK-B" and update_movers.yahoo_code("BT.A", "FTSE 100") == "BT-A.L" and update_movers.yahoo_code("BP.", "FTSE 100") == "BP.L"
    old = {"III.L": {"name": "3i", "index": "FTSE 100"}}
    monkeypatch.setattr(update_movers.requests, "get", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert update_movers.companies(old) == {"III.L": ["3i", "FTSE 100"]}                                   # the list didn't load, so the last one is used
    who = {"A": ["Same", "S&P 500"], "B": ["Same", "S&P 500"], "C": ["Stopped", "S&P 400"], "D": ["No prices", "S&P 400"]}
    price = {"A": path(1), "B": path(2, end="2026-12-28"), "C": path(3, end="2026-11-02")}
    out = update_movers.build(who, price, pd.Timestamp("2026-12-28T18:00Z"))
    assert set(out["shares"]) == {"A", "B"} and out["shares"]["B"]["name"] == "Same (B)" and out["shares"]["B"]["day"] == "2026-12-25"       # Monday isn't over yet


def test_the_stored_list():
    data = feeds.movers()
    assert len(data["shares"]) > 900 and pd.Timestamp(data["date"]) >= pd.Timestamp("2026-12-24")
    for line in (simple.LINES[0], .5, simple.LINES[-1]):
        both = [movers.picked(data["shares"], line, 0.0, side) for side in (1, -1)]
        assert all(both) and len(both[0]) + len(both[1]) <= len(data["shares"])
    assert len({r["name"] for r in data["shares"].values()}) == len(data["shares"]) and json.dumps(data)
