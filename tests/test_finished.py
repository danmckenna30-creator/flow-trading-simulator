"""The menu, and the list of finished experiments."""
from pathlib import Path

import pytest
import streamlit as st

from algo_lab import auction_trade, auctions, backtest, finished, trend
from streamlit.testing.v1 import AppTest
from terminal import feeds

ROOT = Path(__file__).resolve().parents[1]
said = lambda app: " ".join(m.value for m in app.markdown)


def menu(monkeypatch, **state):
    """The pages the app gives the menu, by section."""
    seen, real = {}, st.navigation
    monkeypatch.setattr(st, "navigation", lambda pages, **k: seen.update(pages) or real(pages, **k))
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60)
    for k, v in state.items():
        app.session_state[k] = v
    app = app.run()
    assert not app.exception
    return seen


def test_every_page_is_reachable_and_the_menu_is_short(monkeypatch):
    seen = menu(monkeypatch, username="dan")
    pages = [p for group in seen.values() for p in group]
    shown, hidden = ([p for p in pages if p.visibility == v] for v in ("visible", "hidden"))
    assert len(pages) == len(list((ROOT / "views").glob("*.py"))) and len({p.url_path for p in pages}) == len(pages)      # nothing got lost
    assert {p.url_path for p in hidden} - {"market", "rate", "release", "releases", "lesson"} == {"trend", "levels", "auctions", "momentum", "crowd", "momentum-weights", "steady-risk", "safety-limit", "getting-in-earlier"} == {e.path for e in finished.experiments()}
    assert "Finished experiments" in [p.title for p in seen["Algos"]] and len(seen[""]) == 4 and len(shown) == 17
    guest = menu(monkeypatch, guest=True)
    assert [p.title for p in guest["Learning"] if p.visibility == "visible"] == ["Concepts"] and [p.title for p in seen["Learning"]][:2] == ["Concepts", "Test"] and guest[""][-1].title == "Sign in"


def test_the_list_opens_each_one(monkeypatch):
    went = []
    monkeypatch.setattr(st, "switch_page", went.append)
    app = AppTest.from_file(str(ROOT / "views" / "finished.py"), default_timeout=60).run()
    assert not app.exception and said(app).count("Failed.") == 9 and "Passed." not in said(app) and "Still being tracked" in said(app) and "lost £25,149" in said(app)
    for e in finished.experiments():
        next(b for b in app.button if b.key == f"open_{e.path}").click().run()
        assert went[-1] == f"views/{e.page}" and (ROOT / went[-1]).exists()


@pytest.mark.parametrize("name", ["Trend algo", "Auctions"])
def test_the_written_results_match_the_real_tests(name):
    """These two are worked out on their pages and written by hand on the list, so check they agree."""
    e = next(e for e in finished.experiments() if e.name == name)
    if name == "Trend algo":
        final = trend.exam(feeds.gilt_history(), feeds.sonia_history(), "final", unlock=True)
        algo, held = (backtest.score(final[n]) for n in (trend.NORMAL, trend.HOLD))
        tests = trend.passes(algo, held)
        assert e.passed == all(tests.values()) and tests["beats buying and holding"] and not tests["more than luck could explain"]
    else:
        sold = feeds.us_auctions("10Y")
        assert e.passed is False and auctions.passed(auctions.test(feeds.treasury_history()["10Y"], sold))
        assert not auction_trade.passed(auction_trade.test(feeds.treasury_history(), feeds.fed_funds(), sold))
        assert not auctions.gilts_passed(auctions.gilt_test(feeds.gilt_history()["10Y"], feeds.gilt_auctions()))
