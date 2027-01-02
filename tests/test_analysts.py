"""The analyst label, and the running score of whether it helps."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import analysts
from scripts import update_movers
from terminal import feeds


def test_reading_a_forecast():
    assert analysts.read([30.6, 30.6, 28.5, 26.0, 24.7], 24) == {"change": 23.9, "people": 24, "loss": False}
    assert analysts.read([-4.0, -4.4, -4.5, -4.9, -5.0], 20) == {"change": 20.0, "people": 20, "loss": True}          # a smaller loss is better
    assert analysts.read([2.91, 8.32, 8.45, 8.52, 8.71], 18) is None                                                  # RH in December 2026: 65% in a week
    assert analysts.read([1.29, 1.29, 0.0, 0.0, 0.0], 4) is None and analysts.read([1.0] * 5, 2) is None
    assert analysts.read([1.0, 1.0, float("nan"), 1.0, 1.0], 9) is None


def test_the_label_depends_on_the_side():
    up, down, flat = ({"change": x, "people": 9, "loss": False} for x in (5.0, -5.0, 2.0))
    assert [analysts.label(f, 1) for f in (up, down, flat, None)] == ["Backed", "Not backed", "Not backed", "No data"]
    assert [analysts.label(f, -1) for f in (up, down, flat)] == ["Not backed", "Backed", "Not backed"] and analysts.label(up, 0) == "No data"
    assert "up 5%" in analysts.explain(up) and "down 5%" in analysts.explain(down) and "barely" in analysts.explain(flat)
    assert "lose money" in analysts.explain(up | {"loss": True}) and "enough" in analysts.explain(None)


def test_only_new_signals_are_saved_and_once():
    rows = {t: {"name": t, "forecast": {"change": 5.0, "people": 9, "loss": False}} for t in "ABCD"}
    calls = {"A": (1, "2027-01-05"), "B": (-1, "2027-01-05"), "C": (1, "2026-12-01"), "D": (1, "<2027-01-05")}
    log = analysts.new_signals(rows, calls, "2027-01-04", "2027-01-05", [])
    assert [(s["ticker"], s["label"]) for s in log] == [("A", "Backed"), ("B", "Not backed")]
    rows["A"]["forecast"]["change"] = -50.0
    assert analysts.new_signals(rows, calls, "2027-01-04", "2027-01-06", log) == [] and log[0]["change"] == 5.0


def test_how_a_signal_did():
    days = pd.bdate_range("2027-01-04", periods=80)
    flat = pd.Series(100.0, days)
    rise = pd.Series(100 * 1.01 ** np.arange(80), days)
    price = {"A": rise, "X": flat, "Y": flat, "Z": flat, "UK.L": rise, "V.L": rise}
    signal = lambda t, side: {"ticker": t, "name": t, "side": side, "since": "2027-01-05", "seen": "2027-01-05", "label": "Backed", "change": 5.0}
    log = [signal("A", 1), signal("A", -1), signal("UK.L", 1), signal("GONE", 1)]
    early = analysts.follow(log, {t: p.iloc[:23] for t, p in price.items()})
    assert not any("m1" in s for s in early)                                              # 21 days on from the next close isn't here yet
    month = analysts.follow(log, {t: p.iloc[:24] for t, p in price.items()})
    gain = (1.01 ** 21 - 1) * 100
    assert month[0]["m1"] == pytest.approx(gain, abs=.01) and month[1]["m1"] == pytest.approx(-gain, abs=.01) and "m3" not in month[0]
    assert month[2]["m1"] == 0 and month[3] == log[3]                                     # no better than other UK companies, and one with no price waits
    done = analysts.follow(month, price)
    assert done[0]["m1"] == month[0]["m1"] and done[0]["m3"] == pytest.approx((1.01 ** 63 - 1) * 100, abs=.01)
    assert "m1" not in log[0]
    wrong = rise.drop(pd.Timestamp("2027-01-05"))                                         # the close behind it was a bad price
    assert analysts.follow([signal("A", 1)], {"A": wrong.iloc[:10], "X": flat}) == []


def test_the_score_and_when_to_look_again():
    row = lambda label, **k: {"label": label, **k}
    log = [row("Backed", m1=2.0, m3=4.0), row("Backed", m1=0.0), row("Not backed", m1=-1.0), row("No data")]
    backed, not_backed, none = analysts.score(log)
    assert backed == {"group": "Backed", "signals": 2, "d5": None, "m1": 1.0, "m3": 4.0, "d5_done": 0, "m1_done": 2, "m3_done": 1} and not_backed["m1"] == -1 and none["m1"] is None
    assert not analysts.ready(log) and analysts.ready([row(g, m3=1.0) for g in ("Backed", "Not backed")] * analysts.WANTED)


def test_a_forecast_that_doesnt_load(monkeypatch):
    def fetch(t):
        if t == "NONE":
            raise KeyError("current")
        if t == "GOOD":
            return [1.1, 1.0, 1.0, 1.0, 1.0], 9
        raise OSError
    monkeypatch.setattr(feeds, "forecast", fetch)
    kept = {"change": 9.0, "people": 5, "loss": False, "day": "2027-01-01"}
    old = {t: {"forecast": kept} for t in ("NONE", "DOWN")} | {"STALE": {"forecast": kept | {"day": "2026-12-01"}}}
    out = update_movers.forecasts(["GOOD", "NONE", "DOWN", "STALE"], old, "2027-01-05")
    assert set(out) == {"GOOD", "DOWN"} and out["DOWN"] == kept and out["GOOD"]["day"] == "2027-01-05"


def test_the_saved_files():
    rows, log = feeds.movers()["shares"], feeds.signal_log()
    assert sum("forecast" in r for r in rows.values()) > 500
    assert all(s["label"] in (analysts.BACKED, analysts.NOT, analysts.NONE) for s in log)


def test_steady_against_jumpy_and_who_is_watching():
    rows = {"A": {"name": "A", "forecast": {"change": 5.0, "people": 12}, "shape": [1, "Jumpy", .7, 2], "month": 8.1}, "B": {"name": "B", "shape": [1, "Steady", .1, 1], "month": 9.0}}
    a, b = analysts.new_signals(rows, {"A": (1, "2027-01-05"), "B": (-1, "2027-01-05")}, "2027-01-04", "2027-01-05", [])
    assert (a["shape"], a["people"], a["month"]) == ("Jumpy", 12, 8.1) and (b["shape"], b["people"]) == (None, None)          # its year went the other way
    log = [a | {"m1": 2.0}, {"label": "Backed", "shape": "Steady", "people": 4, "m1": 1.0}, {"label": "Backed"}]
    steady, jumpy = analysts.score(log, analysts.SHAPE)
    many, few = analysts.score(log, analysts.COVER)
    assert (steady["signals"], steady["m1"], jumpy["m1"]) == (1, 1.0, 2.0) and (many["m1"], few["m1"]) == (2.0, 1.0) and not analysts.ready(log, analysts.SHAPE)
