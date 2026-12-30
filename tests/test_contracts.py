"""Trades that follow one real delivery month, and estimates between Yahoo's hourly updates."""
import copy
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from algo_lab import contracts, estimate, paper
from terminal import live, ui

ROOT = Path(__file__).resolve().parents[1]
DAYS = pd.bdate_range("2026-10-01", "2027-02-26")


def bars(price, start="2026-12-28", end="2027-02-26"):
    at = pd.date_range(start, end, freq="h", tz="UTC")
    at = at[(at.dayofweek < 5) & (at.hour < 22)]
    p = price if np.ndim(price) == 0 else price.reindex(at.tz_localize(None).normalize(), method="ffill").to_numpy()
    return pd.DataFrame({"Open": p, "Close": p}, at, dtype=float)


def gold(now, feb=None, apr_over=1.10, **leave_out):
    """February and April gold. April costs 10% more all along, so a clumsy roll would look like a 10% profit."""
    feb = pd.Series(2000.0, DAYS) if feb is None else feb
    closes = {"GCG27.CMX": feb, "GCJ27.CMX": feb * apr_over}
    closes = {c: x for c, x in closes.items() if c not in leave_out.get("without", ())}
    return contracts.follow("GC=F", closes, {c: bars(x) for c, x in closes.items()}, pd.Timestamp(now))


def world(now, held="yes", feb=None):
    rng = np.random.default_rng(0)
    long = pd.Series(2000 * np.exp(np.cumsum(rng.normal(.001, .01, 900))), pd.bdate_range(end="2026-12-23", periods=900))
    m = paper.Market.at(long, bars(2000.0), pd.Timestamp(now))
    m.held = gold(now, feb) if held == "yes" else None
    return {"Gold": m}, pd.Timestamp(now)


def account(follow="2026-12-26T12:00:00+00:00", **k):
    a = {"pot": 10_000, "fee": 2.0, "line": .65, "cut": 0.0, "target": 0, "risk": .0025, "opened": "2026-12-26T12:00:00+00:00", "locked": True, "extra": {}, "orders": [], "fills": {}} | k
    return a | ({"follow": follow} if follow else {})


def order(made="2026-12-29T10:00:00+00:00", side=1, **k):
    return {"market": "Gold", "side": side, "made": made, "took": True, "half": None, "out": None, "size": 1.0, "own": True, "why": "x"} | k


def test_the_timetable_is_never_in_a_month_it_could_have_to_deliver():
    for t in contracts.LISTED:
        plan = contracts.timetable(t, pd.Timestamp("2026-12-18"), pd.Timestamp("2028-12-31"))
        moves = [d for d, _ in plan[1:]]
        assert moves == sorted(moves) and len({c for _, c in plan}) == len(plan) and all(d.dayofweek < 5 for d in moves)
        for (_, c), (gone, _) in zip(plan, plan[1:]):
            first = pd.Timestamp(contracts.month(c))
            assert gone < (first + pd.DateOffset(days=14) if t in contracts.FRIDAY else first - pd.Timedelta(days=36) if t == "BZ=F" else first - pd.Timedelta(days=9)), (t, c)
    now = pd.Timestamp("2026-12-30T20:00Z")
    assert contracts.needed("CL=F", now) == ["CLG27.NYM"] and contracts.needed("NG=F", now) == ["NGF27.NYM", "NGG27.NYM"]
    assert contracts.leaves("ES=F", 2027, 3) == pd.Timestamp("2027-03-11") and contracts.month("GCG27.CMX") == "February 2027"
    assert set(contracts.LISTED) == {t for t in paper.MARKETS.values() if t.endswith("=F")} | {"BZ=F"}


@pytest.mark.parametrize("side", [1, -1])
def test_a_roll_isnt_a_profit_or_a_loss(side):
    m, now = world("2027-01-29T12:00Z")
    assert m["Gold"].held.contract == "GCJ27.CMX" and m["Gold"].held.marks().iloc[-1] == pytest.approx(2200)
    t = paper.results(m, account(orders=[order(side=side)]), now)["yours"][0]
    size, held_for = t["pounds"], (t["path"].index[-1] - t["in"][0]).total_seconds() / (365 * 86400)
    assert t["in"][1] == 2000 and t["rolled"] == 1 and t["contract"] == "GCJ27.CMX"
    assert t["profit"] == pytest.approx(-(2 + 3 * size * .0005 + size * .03 * held_for))        # only costs: the fee, getting in, and selling and buying at the roll
    before, now = world("2027-01-19T12:00Z")
    assert paper.results(before, account(orders=[order(side=side)]), now)["yours"][0]["rolled"] == 0


def test_real_moves_still_count_on_both_sides_of_a_roll():
    feb = pd.Series(np.linspace(2000, 2400, len(DAYS)), DAYS)
    m, now = world("2027-02-10T12:00Z", feb=feb)
    t = paper.results(m, account(orders=[order(out="2027-02-09T10:00:00+00:00")], fee=0.0), now)["yours"][0]
    moved = feb[pd.Timestamp("2027-02-09")] / feb[pd.Timestamp("2026-12-29")] - 1
    assert t["status"] == "Closed" and t["profit"] + t["costs"] == pytest.approx(t["pounds"] * moved, rel=1e-6)
    assert t["out"][1] == pytest.approx(feb[pd.Timestamp("2027-02-09")] * 1.1)                  # the price is April's own


def test_a_roll_waits_for_both_closes_and_old_prices_come_from_the_file():
    cut = {"GCG27.CMX": pd.Series(2000.0, DAYS.drop("2027-01-20")), "GCJ27.CMX": pd.Series(2200.0, DAYS.drop("2027-01-20"))}
    early = contracts.follow("GC=F", cut, {}, pd.Timestamp("2027-01-20T23:00Z"))
    assert early.contract == "GCG27.CMX" and not early.rolls
    late = contracts.follow("GC=F", cut, {}, pd.Timestamp("2027-01-23T12:00Z"))
    assert late.contract == "GCJ27.CMX" and late.rolls[0][1] == pytest.approx(2000 / 2200)
    assert contracts.follow("GC=F", {"GCJ27.CMX": cut["GCJ27.CMX"]}, {}, pd.Timestamp("2027-01-23T12:00Z")) is None      # it doesn't guess


def test_turning_it_on_leaves_finished_trades_alone():
    m, now = world("2026-12-30T20:00Z")
    m["Gold"].held = contracts.follow("GC=F", {"GCG27.CMX": pd.Series(2100.0, DAYS)}, {"GCG27.CMX": bars(pd.Series(np.linspace(2050, 2150, len(DAYS)), DAYS))}, now)
    a = account(None, orders=[order("2026-12-28T10:00:00+00:00", out="2026-12-29T10:00:00+00:00"), order("2026-12-29T15:00:00+00:00")])
    before = paper.results(m, a, now)["yours"]
    kept = copy.deepcopy(a["fills"])
    old, new = paper.both_ways(m, a, now)
    assert a["fills"] == kept and "follow" not in a                                               # looking changes nothing
    assert old["yours"][0]["profit"] == new["yours"][0]["profit"] == before[0]["profit"] and old["yours"][1]["profit"] != new["yours"][1]["profit"]
    a["follow"] = now.isoformat()
    after = paper.results(m, a, now)["yours"]
    assert after[0]["profit"] == before[0]["profit"] and after[1]["profit"] == new["yours"][1]["profit"] and all(a["fills"][k] == v for k, v in kept.items())
    later = paper.results(m, a, now + pd.Timedelta(days=3))["yours"]
    assert later[0]["profit"] == before[0]["profit"]


def test_one_that_didnt_load_never_uses_the_other_prices():
    m, now = world("2026-12-30T20:00Z", held="no")
    m["Gold"].lost = True
    assert paper.ready(m, account()) == {} and paper.ready(m, account(None)) == m
    assert paper.open_account(1000, 1, .5, 0, 0, now)["follow"] == now.isoformat()


def test_the_nightly_save_only_touches_the_last_week():
    spec = importlib.util.spec_from_file_location("update_contracts", ROOT / "scripts" / "update_contracts.py")
    u = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(u)
    today, days = pd.Timestamp("2027-01-20"), pd.bdate_range("2027-01-04", "2027-01-20")
    old = {"GONE": pd.Series(1.0, days[:3]), "HERE": pd.Series(1.0, days[:-2])}
    t = u.merged(old, pd.DataFrame({"HERE": 2.0}, days), today).set_index(["contract", "date"])["close"]
    assert len(t["GONE"]) == 3 and t["HERE"][pd.Timestamp("2027-01-05")] == 1 and t["HERE"][pd.Timestamp("2027-01-19")] == 2 and today not in t["HERE"].index


# ── Estimates ──

def pair(noise=0.0, hours=1.0):
    """Two weeks of a future and its fund, where the future's prices stopped arriving a while ago."""
    at = pd.DatetimeIndex([t for d in pd.bdate_range("2026-12-16", "2026-12-30") for t in pd.date_range(d + pd.Timedelta(hours=14, minutes=30), d + pd.Timedelta(hours=20), freq="5min", tz="UTC")])
    rng = np.random.default_rng(3)
    steps = rng.normal(0, .001, len(at))
    fund, future = (pd.Series(p * np.exp(np.cumsum(s)), at) for p, s in ((300, steps), (3500, steps + rng.normal(0, 1, len(at)) * noise)))
    return future[future.index <= at[-1] - pd.Timedelta(hours=hours)], fund, at[-1] + pd.Timedelta(minutes=10)


def test_an_estimate_moves_the_last_real_price_by_the_fund():
    future, fund, now = pair()
    g = estimate.guess(future, fund, now)
    assert g["real"] == future.iloc[-1] and g["price"] == pytest.approx(3500 * fund.iloc[-1] / 300) and g["within"] < 1e-6
    assert estimate.guess(*pair(noise=.0001)) ["within"] > 0


@pytest.mark.parametrize("why, future, fund, now", [
    ("the fund doesn't follow it", *pair(noise=.002)), ("already up to date", *pair(hours=0)), ("too old to guess from", *pair(hours=4)),
    ("the fund has shut", *pair()[:2], pair()[2] + pd.Timedelta(hours=2))], ids=lambda x: x if isinstance(x, str) else "")
def test_no_estimate_when_it_wouldnt_mean_much(why, future, fund, now):
    assert estimate.guess(future, fund, now) is None


def test_an_estimate_always_says_so(monkeypatch):
    said = []
    monkeypatch.setattr(ui, "html", said.append)
    ui.estimate(None, str)
    assert not said
    ui.estimate(estimate.guess(*pair(noise=.0001)), lambda v: f"{v:.1f}")
    assert "Estimate 3" in said[0] and "Not a real price" in said[0] and "4 in 5" in said[0]
    assert "estimate" not in (ROOT / "algo_lab" / "paper.py").read_text(encoding="utf-8").lower()      # the account never sees one
    assert live.estimate("KC=F", pd.Series(dtype=float)) is None


def test_an_older_account_is_shown_both_ways_and_only_changes_when_told(monkeypatch):
    from streamlit.testing.v1 import AppTest
    m, now = world("2026-12-30T20:00Z")
    m["Gold"].held = contracts.follow("GC=F", {"GCG27.CMX": pd.Series(2100.0, DAYS)}, {"GCG27.CMX": bars(pd.Series(np.linspace(2050, 2150, len(DAYS)), DAYS))}, now)
    monkeypatch.setattr(live, "paper_markets", lambda markets, now: m)
    monkeypatch.setattr(live, "estimate", lambda *a: None)
    app = AppTest.from_file(str(ROOT / "views" / "trading.py"), default_timeout=60)
    app.session_state["paper"] = account(None, orders=[order()], attempt=1)
    app = app.run()
    text = lambda: " ".join(x.value for x in app.markdown)
    assert not app.exception and "Following contracts" in text() and "February 2027" in text() and "follow" not in app.session_state["paper"]
    app = app.button(key="paper_follow").click().run()
    assert not app.exception and app.session_state["paper"]["follow"] and "Following contracts" not in text()
    app.query_params["market"] = "GC=F"
    app = app.run()
    assert not app.exception and "February 2027 contract" in text()
