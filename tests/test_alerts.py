"""Phone alerts: said once, only when something changed, and nothing private in the log."""
import copy
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from algo_lab import alerts, paper, simple
from terminal import live, notify, store
from test_paper import OPENED, account, order, turned, world

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import send_alerts  # noqa: E402

MORNING = [f"{d}T06:41Z" for d in ("2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02", "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08")]


def fell(m):
    """The big fall on 30 December, as it was known that morning."""
    x, now = turned("2026-12-30")[0]["Gold"], pd.Timestamp(m)
    return {"Gold": paper.Market.at(x.daily, x.bars, now)}


def mornings(make, a):
    """What it says each morning, passing on what it remembered as text, the way the sheet does."""
    state, out = None, {}
    for m in MORNING:
        markets, kept = make(m), copy.deepcopy(a)
        says, state = alerts.check(markets, a, state, pd.Timestamp(m))
        assert {**a, "fills": 0} == {**kept, "fills": 0}                                          # it never touches your trades
        state = json.loads(json.dumps(state))
        if says:
            out[m[:10]] = [s["title"] for s in says]
    return out


def test_the_first_check_says_hello_and_then_its_quiet():
    said = mornings(lambda m: world(now=m)[0], account(orders=[order()]))
    assert said == {"2026-12-29": ["Phone alerts are working"]}


def test_momentum_going_is_said_once():
    said = mornings(fell, account(orders=[order()], line=1.4))
    lost = {k: v for k, v in said.items() if k != "2026-12-29"}
    assert list(lost)[0] == "2026-12-31" and lost["2026-12-31"][0].startswith("Gold: momentum")     # the morning after that close
    everything = [t for v in lost.values() for t in v]
    assert len(everything) == len(set(everything)) <= 2                                             # gone once, and flipped once at most
    assert mornings(fell, account(line=1.4)) == {"2026-12-29": ["Phone alerts are working"]}      # not in it
    own = account(orders=[order(own=True, why="x")], line=1.4)
    assert list(mornings(fell, own)) == ["2026-12-29"]


def test_a_trade_taken_after_the_momentum_went_is_not_news():
    a = account(orders=[order(made="2027-01-04T10:00Z")], line=1.4)
    make = fell
    first = alerts.check(make(MORNING[4]), a | {"orders": []}, None, pd.Timestamp(MORNING[4]))[1]
    says, state = alerts.check(make(MORNING[5]), a, first, pd.Timestamp(MORNING[5]))
    assert says == [] and list(state["told"].values())[0]["said"] in (simple.GONE, simple.FLIPPED)


def test_the_rule_closing_a_trade_and_a_new_signal():
    crash = lambda m: {"Gold": paper.Market(world(now=m)[0]["Gold"].daily.pipe(lambda d: d.where(d.index < "2026-12-30", d * .3)), world(now=m)[0]["Gold"].bars)}
    said = mornings(crash, account(orders=[order()]))
    assert said["2026-12-31"] == ["Gold: the rule now says sell"] and len(said) == 2                # one line for both, not a close and a signal
    assert mornings(crash, account())["2026-12-31"] == ["Gold: new sell signal"]
    out = account(orders=[order(out="2026-12-29T10:00Z")])
    assert mornings(crash, out)["2026-12-31"] == ["Gold: new sell signal"]                          # you'd already got out


def test_take_profit_and_getting_out_yourself():
    said = mornings(lambda m: world(up="2026-12-30", now=m)[0], account(orders=[order()], target=500))
    assert [v for k, v in said.items() if k > "2026-12-29"] == [["Gold: take profit hit"]]
    assert list(mornings(lambda m: world(now=m)[0], account(orders=[order(out="2026-12-30T10:00Z")]))) == ["2026-12-29"]


def test_prices_missing_for_a_day_and_a_new_simulation():
    a, make = account(orders=[order()], line=1.4), fell
    _, one = alerts.check(make(MORNING[0]), a, None, pd.Timestamp(MORNING[0]))
    says, two = alerts.check({}, a, one, pd.Timestamp(MORNING[2]))
    assert says == [] and two["told"] == one["told"] and two["seen"] == one["seen"]
    assert alerts.check(make(MORNING[3]), a, two, pd.Timestamp(MORNING[3]))[0]                      # said a day late, not lost
    fresh = a | {"opened": (OPENED + pd.Timedelta(days=1)).isoformat(), "orders": []}
    assert alerts.check(make(MORNING[3]), fresh, two, pd.Timestamp(MORNING[3]))[0] == []


def test_losing_it_again_soon_is_not_news(monkeypatch):
    m, now = fell(MORNING[7]), pd.Timestamp(MORNING[7])
    a = account(orders=[order()], line=1.4)
    made = a["orders"][0]["made"]
    before = lambda well: {"opened": a["opened"], "seen": {"Gold": "2027-01-05"}, "told": {made: {"said": simple.FLIPPED, "well": well}}}
    assert alerts.check(m, a, before("2026-12-20"), now)[0] == []
    fine, later = world(now=MORNING[7])
    assert alerts.check(fine, a, before("2026-12-20"), later)[1]["told"][made]["said"] == simple.FLIPPED
    assert alerts.check(fine, a, before("2026-12-10"), later)[1]["told"][made]["said"] == ""        # back for three weeks, so losing it would count again


@pytest.fixture
def job(monkeypatch):
    saved, sent = {}, []
    user = {"alerts": {"channel": "macro-made-up"}, "paper": account(orders=[order()], line=1.4)}
    monkeypatch.setenv("GCP_SERVICE_ACCOUNT_JSON", '{"private_key": "made-up"}')
    monkeypatch.setattr(send_alerts, "WAIT", 0)
    monkeypatch.setattr(store, "every_user", lambda: {"dan": user, "off": {"paper": user["paper"], "alerts": None}, "none": {"alerts": {"channel": "x"}}})
    monkeypatch.setattr(store, "save_user", lambda n, k, v: saved.update({(n, k): v}) or True)
    monkeypatch.setattr(live, "paper_markets", lambda markets, now: {n: turned("2026-12-30")[0]["Gold"] for n in markets})
    monkeypatch.setattr(notify, "send", lambda *a: sent.append(a) or True)
    return saved, sent, user


def test_the_morning_job(job, capsys):
    saved, sent, _ = job
    assert send_alerts.main() == 0 and list(saved) == [("dan", "alerts_state")] and len(sent) == 1                       # only people with it on, and never your trades
    assert sent[0][0] == "macro-made-up" and "Gold" in sent[0][2] and sent[0][3].endswith("?market=GC%3DF")
    log = capsys.readouterr().out
    assert log == "Accounts checked: 1. Messages sent: 1. Failed: 0.\n"                                                  # nothing private


def test_when_the_job_goes_wrong(job, monkeypatch, capsys):
    saved, sent, _ = job
    monkeypatch.setattr(notify, "send", lambda *a: False)
    assert send_alerts.main() == 1 and not saved                                                                         # not marked as said, so it tries again
    monkeypatch.setattr(live, "paper_markets", lambda markets, now: {})
    assert send_alerts.main() == 1 and not saved
    assert "Gold" not in (log := capsys.readouterr().out) and "macro-made-up" not in log and "dan" not in log
    monkeypatch.setenv("GCP_SERVICE_ACCOUNT_JSON", "not a key")
    assert send_alerts.main() == 1
    monkeypatch.delenv("GCP_SERVICE_ACCOUNT_JSON")
    assert send_alerts.main() == 0                                                                                       # not set up yet isn't a failure


def test_the_key_works_as_a_file_or_as_streamlit_has_it():
    want = {"type": "service_account", "private_key": "a\nb"}
    assert store._key(json.dumps(want)) == want
    assert store._key('[gcp_service_account]\ntype = "service_account"\nprivate_key = "a\\nb"\n') == want
    assert store._key('type = "service_account"\nprivate_key = """a\nb"""\n') == want
    assert store._key("hello") is None and store._key('{"type": "x"}') is None


def test_turning_them_on_and_off(monkeypatch):
    from test_pages import button, run
    saved, sent = {}, []
    monkeypatch.setattr(store, "save_user", lambda n, k, v: saved.update({k: v}) or True)
    monkeypatch.setattr(notify, "send", lambda *a: sent.append(a) or True)
    app = button(run("account.py", username="dan"), "Turn on phone alerts").click().run()
    channel = saved["alerts"]["channel"]
    assert not app.exception and app.code[0].value == channel and len(channel) > 25
    app = button(app, "Send a test").click().run()
    assert not app.exception and sent[0][0] == channel and app.success
    app = button(app, "Turn off").click().run()
    assert not app.exception and saved["alerts"] is None and button(app, "Turn on phone alerts")
    monkeypatch.setattr(store, "save_user", lambda *a: False)
    app = button(app, "Turn on phone alerts").click().run()
    assert app.error and not app.session_state["alerts"]


def test_messages_wait_for_the_morning(job, monkeypatch):
    at = lambda t: notify.morning(pd.Timestamp(t))
    assert at("2026-12-29T23:41Z") == at("2026-12-30T04:46Z") == pd.Timestamp("2026-12-30T07:00Z")      # on time, or five hours late
    assert at("2026-12-30T07:00Z") is None and at("2026-12-30T13:00Z") is None                          # already day, so straight away
    assert at("2027-06-30T23:41Z") == pd.Timestamp("2027-07-01T06:00Z")                                 # 7am in summer time
    _, sent, _ = job
    monkeypatch.setattr(notify, "morning", lambda now: "7am")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    send_alerts.main()
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")                                        # run by hand, so now
    send_alerts.main()
    assert [s[4] for s in sent] == ["7am", None]


def test_the_time_is_passed_on(monkeypatch):
    posted = []
    monkeypatch.setattr(notify.requests, "post", lambda url, json, timeout: posted.append((url, json)) or type("R", (), {"status_code": 200}))
    assert notify.send("made-up", "a", "b") and notify.send("made-up", "a", "b", at=pd.Timestamp("2026-12-30T07:00Z"))
    assert "delay" not in posted[0][1] and posted[1][1]["delay"] == "1798614000" and "made-up" not in posted[0][0]
