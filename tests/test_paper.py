"""The fake money account: no price already known, every cost paid, and both accounts judged the same way."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import paper, simple

OPENED = pd.Timestamp("2026-12-26T00:10Z")          # a Saturday, so everything is shut


def world(way=1, now="2027-01-08T15:02Z", jump=None, up=None):
    """A steady trend with a little noise. Bars are five minutes long, from Sunday night to Friday night."""
    now, days = pd.Timestamp(now), pd.bdate_range("2023-01-02", "2027-01-08")
    r = np.random.default_rng(1).normal(way * .002, .01, len(days))
    if jump:
        r[days >= jump] -= way * .1
    if up:
        r[days == up] += .1
    daily = pd.Series(100 * np.exp(np.cumsum(r)), days)
    t = pd.date_range("2026-12-20T23:00Z", "2027-01-08T22:00Z", freq="5min")
    t = t[((t.day_of_week < 4) | ((t.day_of_week == 4) & (t.hour < 22)) | ((t.day_of_week == 6) & (t.hour >= 23)))]
    level = np.interp(t.as_unit("ns").asi8, (days.tz_localize("UTC") + pd.Timedelta(hours=22)).as_unit("ns").asi8, daily)
    return {"Gold": paper.Market.at(daily, pd.DataFrame({"Open": level, "Close": level * 1.0001}, t), now)}, now


def account(**k):
    return paper.open_account(10_000, k.pop("fee", 2.0), .5, 0.0, k.pop("target", 0), OPENED) | k


def order(made=OPENED, **k):
    return {"market": "Gold", "side": 1.0, "made": pd.Timestamp(made).isoformat(), "took": True, "half": None, "out": None} | k


def test_a_day_still_trading_is_not_a_close():
    m, _ = world(now="2026-12-30T15:00Z")
    assert m["Gold"].daily.index[-1] == pd.Timestamp("2026-12-29") and m["Gold"].bars.index[-1] <= pd.Timestamp("2026-12-30T15:00Z")
    assert world(now="2026-12-30T23:00Z")[0]["Gold"].daily.index[-1] == pd.Timestamp("2026-12-30")


def test_an_order_waits_for_the_next_price_and_never_gets_an_old_one():
    m = world()[0]["Gold"]
    assert m.fill(pd.Timestamp("2026-12-26T00:10Z"))[0] == pd.Timestamp("2026-12-27T23:00Z")             # shut, so Sunday night
    assert m.fill(pd.Timestamp("2026-12-29T14:01Z"))[0] == pd.Timestamp("2026-12-29T14:05Z")
    assert m.fill(pd.Timestamp("2027-01-08T15:01Z")) is None                                             # the feed isn't there yet
    r = paper.results(world(now="2026-12-26T00:20Z")[0], account(orders=[order()]), pd.Timestamp("2026-12-26T00:20Z"))
    assert r["yours"][0]["status"] == "Waiting for a price" and r["you"] == r["rule"] == 10_000


def test_the_money_adds_up_by_hand():
    m, now = world()
    r = paper.results(m, account(orders=[order()]), now)
    t, x = r["yours"][0], m["Gold"]
    start, end = x.bars["Open"][pd.Timestamp("2026-12-27T23:00Z")], x.bars["Close"].iloc[-1]
    size = 25 / simple.normal_month(x.daily[:"2026-12-25"])[-1]
    held = (x.bars.index[-1] - pd.Timestamp("2026-12-27T23:00Z")).total_seconds() / 86400 / 365
    costs = 2 + size * simple.COST + size * paper.HOLDING * held
    assert t["status"] == "Open" and t["costs"] == pytest.approx(costs) and t["profit"] == pytest.approx(size * (end / start - 1) - costs)
    assert r["you"] == pytest.approx(10_000 + t["profit"]) and r["you"] == pytest.approx(r["rule"])      # same trade, same time, same result


def test_getting_out_and_selling_half():
    m, now = world()
    out, half = "2027-01-05T10:00Z", "2026-12-30T10:00Z"
    whole = paper.results(m, account(orders=[order(out=out)]), now)["yours"][0]
    early = paper.results(m, account(orders=[order(out=half)]), now)["yours"][0]
    split = paper.results(m, account(orders=[order(out=out, half=half)]), now)["yours"][0]
    assert whole["status"] == split["status"] == "Closed" and split["half"] == "Sold half" and whole["out"][0] == pd.Timestamp(out)
    assert split["profit"] == pytest.approx((whole["profit"] + early["profit"]) / 2 - 2)                 # one extra fee
    assert paper.results(m, account(orders=[order(out="2026-12-26T12:00Z")]), now)["yours"][0]["status"] == "Cancelled"


def test_the_rule_changing_its_mind_closes_both():
    m, now = world(jump="2026-12-30")
    r = paper.results(m, account(orders=[order()]), now)
    first = r["rule_trades"][0]
    assert r["yours"][0]["status"] == first["status"] == "Closed" and r["yours"][0]["out"] == first["out"]
    assert [t["side"] for t in r["rule_trades"]] == [1.0, -1.0] and first["out"][0].hour == 23           # out and the other way at the same price
    readings = {"Gold": simple.now(m["Gold"].daily, "Gold")}
    assert paper.undecided(readings, account(orders=[order()])) == ["Gold"]
    assert paper.undecided(readings, account(orders=[order(), order(now, side=-1.0, took=False)])) == []


def test_take_profit_and_costs():
    m, now = world(up="2026-12-30")
    free = paper.results(m, account(orders=[order()], target=500), now)["yours"][0]
    assert free["status"] == "Closed" and free["out"][0] == pd.Timestamp("2026-12-30T23:00Z") and free["profit"] > 12.5 - 3
    m, now = world()
    small = paper.open_account(1_000, 2.0, .5, 0.0, 0, OPENED) | {"orders": [order()]}
    assert paper.results(m, small, now)["yours"][0]["costs"] / 1_000 > 5 * paper.results(m, account(orders=[order()]), now)["yours"][0]["costs"] / 10_000


def test_order_prices_are_kept_and_never_change():
    m, now = world()
    a = account(orders=[order()])
    first = paper.results(m, a, now)
    assert first["changed"] and not paper.results(m, a, now)["changed"]
    gone = {"Gold": paper.Market(m["Gold"].daily, m["Gold"].bars.iloc[-50:])}                            # the feed has moved on
    assert paper.results(gone, a, now)["yours"][0]["in"] == first["yours"][0]["in"]
    late = paper.results(gone, account(orders=[order()]), now)["yours"][0]["in"]                         # nobody looked in time, so the next close
    assert late[0] == pd.Timestamp("2026-12-28T23:00Z")


def test_equities_and_bonds_join_an_account_that_was_already_open():
    m, now = world()
    everything = {name: m["Gold"] for name in paper.MARKETS}
    a = account(orders=[order(), order(market="S&P 500", made="2026-12-27T15:00Z"), order(market="UK gilts", made="2026-12-29T10:00Z")])
    r = paper.results(everything, a, now)
    first = {t["market"]: t["in"] for t in r["rule_trades"]}
    assert len(first) == 22 and set(first.values()) == {first["Gold"]} and not r["missing"]             # nobody gets a head start
    assert all(utc >= paper.ADDED for utc in (pd.Timestamp(k.split("|")[1]) for k in a["fills"] if not k.startswith(tuple(paper.KINDS["Commodities"]))))
    kinds = paper.by_kind(r)
    assert sum(k["you"] for k in kinds) == pytest.approx(r["you"] - 10_000) and sum(k["rule"] for k in kinds) == pytest.approx(r["rule"] - 10_000)
    assert all(k["you"] for k in kinds)


def test_a_new_account_never_joins_before_it_opened():
    m, now = world()
    late = paper.open_account(10_000, 2.0, .5, 0.0, 0, pd.Timestamp("2027-01-05T10:00Z"))
    assert {t["in"][0] for t in paper.results({"DAX": m["Gold"], "Gold": m["Gold"]}, late, now)["rule_trades"]} == {pd.Timestamp("2027-01-05T10:00Z")}


def test_trade_size_is_a_setting():
    m, now = world()
    a, b = (paper.results(m, account(orders=[order()], fee=0.0, risk=x), now)["yours"][0] for x in (.0025, .005))
    assert b["size"] == pytest.approx(2 * a["size"]) and b["profit"] == pytest.approx(2 * a["profit"])


def test_what_is_kept_when_it_ends():
    m, now = world()
    a = account(orders=[order()])
    kept = paper.record(a, paper.results(m, a, now), now)
    assert kept["trades"] == 1 and kept["line"] == .5 and kept["you"] == round(paper.results(m, a, now)["you"], 2)
    a = account(orders=[order(took=False)])
    assert paper.record(a, paper.results(m, a, now), now) is None                                        # only the rule traded


def test_the_worst_fall_shown_matches_the_test():
    import json
    from terminal import feeds
    assert paper.WORST == pytest.approx(-json.loads((feeds.DATA / "simple_test.json").read_text())["build"]["fall"] / simple.WORTH, abs=.001)
