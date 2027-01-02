"""The alarm on the rule: quiet when there's nothing wrong, and loud when there is."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import health


def log(weekly, each=10, seed=0, start="2027-01-04", month=True) -> list[dict]:
    """Ten signals a week. weekly is how far off chance each week's are, in normal moves."""
    rng, out = np.random.default_rng(seed), []
    for k, x in enumerate(weekly):
        for _ in range(each):
            s = {"seen": str((pd.Timestamp(start) + pd.Timedelta(weeks=k)).date()), "month": 8.0, "d5": (x + rng.normal()) * 8 * np.sqrt(5 / 21)}
            out.append(s | ({"m1": (x + rng.normal()) * 8} if month else {}))
    return out


def test_false_alarms_come_about_every_three_years():
    assert health.false_alarms(health.LINE) / 52 == pytest.approx(3, abs=.35)


def test_it_waits_then_says_normal():
    assert health.check([])["state"] == health.SOON and health.check(log([0] * 11))["state"] == health.SOON
    good = health.check(log([.3] * 30))
    assert good["state"] == health.NORMAL and good["weeks"] == 30 and good["level"] < 1


def test_it_goes_off_when_the_rule_breaks():
    broken = [.2] * 20 + [-.6] * 12
    assert health.check(log(broken))["state"] == health.STRUGGLING
    assert health.check(log(broken, month=False))["state"] == health.WATCH                    # nothing from after a month yet
    fine_later = [s | {"m1": 5.0} for s in log(broken)]
    assert health.check(fine_later)["state"] == health.WATCH


def test_signals_that_move_together_count_for_less():
    one, many = ([{"seen": "2027-01-04", "month": 8.0, "d5": 4.0}] * n for n in (1, 100))
    a, b = (float(health.weeks(x, "d5").iloc[0]) for x in (one, many))
    assert a < b < 5 * a                                                                      # a hundred separate ones would be ten times as much
    wild = health.weeks([{"seen": "2027-01-04", "month": 1.0, "d5": 900.0}], "d5")
    assert float(wild.iloc[0]) == pytest.approx(health.MOST / health.SPREAD["d5"])


def test_signals_saved_before_this_are_left_out():
    assert health.check([{"seen": "2026-12-30", "label": "Backed", "d5": 3.0, "m1": 2.0}])["weeks"] == 0
