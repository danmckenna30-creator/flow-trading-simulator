"""Trade ideas on commodities follow one real delivery month."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from algo_lab import contracts
from terminal import ideas, live
from terminal.config import IDEA_ASSETS

ROOT = Path(__file__).resolve().parents[1]
DAYS = pd.bdate_range("2026-12-01", "2027-02-26")


def bars(close, spread=.005, days=DAYS):
    c = pd.Series(np.broadcast_to(np.asarray(close, float), len(days)), days)
    return pd.DataFrame({"High": c * (1 + spread), "Low": c * (1 - spread), "Close": c})


def upto(day, table):
    return lambda c: (lambda x: x[x.index <= day])(table.get(c, pd.DataFrame(index=pd.DatetimeIndex([]))))


def idea(**k):
    return {"id": 1, "asset": "Gold", "direction": "BUY", "entry_price": 100.0, "target": 104.0, "stop": 98.0, "date": "2027-01-11 10:00", "horizon": "1 Month", "status": "Open",
            "pnl_pct": 0.0, "risk_reward": 2.0, "rationale": "x", "contract": "GCG27.CMX"} | k


@pytest.mark.parametrize("way, levels", [("BUY", {}), ("SELL", {"target": 96.0, "stop": 102.0})])
def test_a_roll_moves_the_levels_and_never_closes_an_idea(way, levels):
    table, today = {"GCG27.CMX": bars(100), "GCJ27.CMX": bars(110)}, pd.Timestamp("2027-01-27")
    out = ideas.score_contract(idea(direction=way, **levels), "GC=F", upto(today, table), today)
    first = idea(direction=way, **levels)
    assert out["status"] == "Open" and out["contract"] == "GCJ27.CMX" and out["rolled"] == "2027-01-20" and out["pnl_pct"] == 0
    assert all(out[k] == pytest.approx(first[k] * 1.1) for k in ideas.LEVELS) and out["first"] == {k: first[k] for k in ideas.LEVELS} | {"contract": "GCG27.CMX"}
    again = ideas.score_contract(out, "GC=F", upto(today, table), today)
    assert again == out                                                                         # visiting twice doesn't roll it twice


def test_real_moves_close_it_on_either_side_of_a_roll():
    today = pd.Timestamp("2027-02-05")
    early = bars(np.where(DAYS >= "2027-01-14", 97.0, 100.0))
    out = ideas.score_contract(idea(), "GC=F", upto(today, {"GCG27.CMX": early, "GCJ27.CMX": bars(110)}), today)
    assert "Lost" in out["status"] and out["closed"] == "2027-01-14" and out["contract"] == "GCG27.CMX" and out["pnl_pct"] == -2
    late = bars(np.where(DAYS >= "2027-01-25", 116.0, 110.0))
    out = ideas.score_contract(idea(), "GC=F", upto(today, {"GCG27.CMX": bars(100), "GCJ27.CMX": late}), today)
    assert "Won" in out["status"] and out["closed"] == "2027-01-25" and out["pnl_pct"] == 4      # 4% away when it was written, and still 4%


def test_it_waits_for_both_closes_and_says_when_prices_are_missing():
    table = {"GCG27.CMX": bars(100), "GCJ27.CMX": bars(110, days=DAYS.drop("2027-01-20"))}
    day = pd.Timestamp("2027-01-21")
    assert ideas.score_contract(idea(), "GC=F", upto(day, table), day)["contract"] == "GCG27.CMX"
    day = pd.Timestamp("2027-01-25")
    assert ideas.score_contract(idea(), "GC=F", upto(day, table), day)["target"] == pytest.approx(114.4)
    for table, day in (({}, "2027-01-15"), ({"GCG27.CMX": bars(100)}, "2027-01-28"), ({"GCG27.CMX": bars(100, days=DAYS[:10])}, "2027-01-19")):
        with pytest.raises(ideas.NoPrices):
            ideas.score_contract(idea(), "GC=F", upto(pd.Timestamp(day), table), pd.Timestamp(day))


GAS = idea(asset="Natural gas", entry_price=3.08, target=3.20, stop=3.02, date="2026-12-29 21:00")
WEEK = pd.DatetimeIndex(["2026-12-28", "2026-12-29", "2026-12-30"])


def gas(monkeypatch=None):
    """What really happened: Yahoo went from January at 3.08 to February at 2.73. February itself went from 2.77 to 2.73."""
    real = pd.DataFrame({"High": [3.017, 2.80, 2.78], "Low": [2.76, 2.72, 2.72], "Close": [2.771, 2.766, 2.733]}, WEEK)
    yahoo = pd.DataFrame({"High": [3.276, 3.152, 2.78], "Low": [2.904, 2.894, 2.72], "Close": [2.987, 3.080, 2.733]}, WEEK)
    if monkeypatch:
        monkeypatch.setattr(live, "contract_bars", lambda c: real if c == "NGG27.NYM" else pd.DataFrame())
        monkeypatch.setattr(live, "bars", lambda t, start: yahoo[yahoo.index >= start])
        monkeypatch.setattr(live, "last_price", lambda t: 2.733)
        monkeypatch.setattr(pd.Timestamp, "now", classmethod(lambda cls, tz=None: pd.Timestamp("2026-12-30 22:00", tz=tz)))
    return real, yahoo


def old_idea(**k):
    return {a: b for a, b in (GAS | k).items() if a != "contract"}


def test_an_older_idea_moves_to_the_real_contracts_prices():
    real, yahoo = gas()
    of = lambda c: real if c == "NGG27.NYM" else pd.DataFrame()
    assert "Lost" in ideas.score(old_idea(), yahoo[yahoo.index >= "2026-12-29"])["status"]        # what used to happen
    new = ideas.pinned(old_idea(), "NG=F", of, yahoo)
    assert new["contract"] == "NGG27.NYM" and new["entry_price"] == pytest.approx(2.766) and new["stop"] / new["entry_price"] == pytest.approx(3.02 / 3.08)
    assert ideas.score_contract(new, "NG=F", of, pd.Timestamp("2026-12-30"))["status"] == "Open"
    same = ideas.pinned(old_idea(entry_price=2.77, target=2.9, stop=2.7), "NG=F", of, yahoo)
    assert same["entry_price"] == 2.77 and "first" not in same                                    # written down in February already
    assert ideas.pinned(old_idea(), "NG=F", lambda c: pd.DataFrame(), yahoo) is None


def page(ideas_now):
    app = AppTest.from_file(str(ROOT / "views" / "ideas.py"), default_timeout=60)
    app.session_state["trade_ideas"] = ideas_now
    return app.run()


def words(app):
    return " ".join(m.value for m in app.markdown)


def test_the_page_changes_nothing_until_the_button(monkeypatch):
    gas(monkeypatch)
    app = page([old_idea()])
    assert not app.exception and "Follow the real contracts" in [b.label for b in app.button] and "Lost" in words(app)
    kept = app.session_state["trade_ideas"][0]
    assert kept["status"] == "Open" and kept["entry_price"] == 3.08 and "contract" not in kept
    app = app.button(key="ideas_follow").click().run()
    now = app.session_state["trade_ideas"][0]
    assert not app.exception and now["contract"] == "NGG27.NYM" and now["status"] == "Open" and "(Feb 27)" in words(app) and "Lost" not in words(app).split("New idea")[0].split("Open")[-1]


@pytest.mark.parametrize("button, status", [("reopen_1", "Open"), ("leave_1", "❌ Lost")])
def test_a_wrongly_closed_idea_is_only_reopened_if_you_say_so(monkeypatch, button, status):
    gas(monkeypatch)
    app = page([old_idea(status="❌ Lost", closed="2026-12-30", pnl_pct=-1.95)])
    assert not app.exception and "may have closed by mistake" in words(app) and "Lost" in app.session_state["trade_ideas"][0]["status"]
    app = app.button(key=button).click().run()
    assert not app.exception and app.session_state["trade_ideas"][0]["status"] == status and "may have closed by mistake" not in words(app)


def test_one_that_really_closed_isnt_questioned():
    real, yahoo = gas()
    lost = old_idea(status="❌ Lost", closed="2026-12-30", entry_price=3.08, stop=3.05)
    assert ideas.reopened(lost, "NG=F", lambda c: real, yahoo) is None                            # 1% away, and February fell 1.7% at its low


def test_a_new_commodity_idea_saves_its_contract_and_others_dont(monkeypatch):
    gas(monkeypatch)
    for market, contract in (("Natural gas", "NGG27.NYM"), ("Apple", None)):
        app = page([])
        app = app.selectbox[0].set_value(market).run()
        app.text_area[0].set_value("Too cheap")
        app = next(b for b in app.button if b.label == "Add idea").click().run()
        assert not app.exception and app.session_state["trade_ideas"][0].get("contract") == contract
    assert {t for t in IDEA_ASSETS.values() if t.endswith("=F")} <= set(contracts.LISTED)


def test_the_nightly_save_fills_in_late_highs_and_lows_and_keeps_the_rest():
    spec = importlib.util.spec_from_file_location("update_contracts", ROOT / "scripts" / "update_contracts.py")
    u = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(u)
    days, today = pd.bdate_range("2027-01-04", "2027-01-19"), pd.Timestamp("2027-01-20")
    old = pd.DataFrame({"date": days, "contract": "A", "close": 1.0, "high": 1.5, "low": .5})
    old.loc[2, ["high", "low"]] = np.nan
    new = {f: pd.DataFrame({"A": v}, days) for f, v in (("close", 2.0), ("high", 2.5), ("low", 1.5))}
    t = u.table(old, new, today)
    assert t["close"].iloc[0] == 1 and t["high"].iloc[0] == 1.5 and t["high"].iloc[2] == 2.5 and t["close"].iloc[-1] == 2 and not t.isna().any().any()
