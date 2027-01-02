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
    assert len(first) == 36 and set(first.values()) == {first["Gold"]} and not r["missing"]             # nobody gets a head start
    assert all(utc >= paper.ADDED for utc in (pd.Timestamp(k.split("|")[1]) for k in a["fills"] if not k.startswith(tuple(paper.KINDS["Commodities"]))))
    kinds = paper.by_kind(r)
    assert sum(k["picks"] + k["own"] for k in kinds) == pytest.approx(r["you"] - 10_000) and sum(k["rule"] for k in kinds) == pytest.approx(r["rule"] - 10_000)
    assert all(k["picks"] for k in kinds)


def test_a_new_account_never_joins_before_it_opened():
    m, now = world()
    late = paper.open_account(10_000, 2.0, .5, 0.0, 0, pd.Timestamp("2027-01-05T10:00Z"))
    assert {t["in"][0] for t in paper.results({"DAX": m["Gold"], "Gold": m["Gold"]}, late, now)["rule_trades"]} == {pd.Timestamp("2027-01-05T10:00Z")}


def test_trade_size_is_a_setting():
    m, now = world()
    a, b = (paper.results(m, account(orders=[order()], fee=0.0, risk=x), now)["yours"][0] for x in (.0025, .005))
    assert b["pounds"] == pytest.approx(2 * a["pounds"]) and b["profit"] == pytest.approx(2 * a["profit"])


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


def test_your_own_idea_is_scored_apart_and_the_rule_cant_close_it():
    m, now = world(jump="2026-12-30")                                                                    # the rule goes from bought to sold
    a = account(orders=[order(), order(own=True, why="I think it bounces"), order(side=-1.0, own=True, why="I think it falls", out="2026-12-29T10:00Z")])
    r = paper.results(m, a, now)
    picked, mine, against = r["yours"]
    assert picked["status"] == "Closed" and mine["status"] == "Open" and against["status"] == "Closed"
    assert r["picks"] == pytest.approx(picked["profit"]) and r["own"] == pytest.approx(mine["profit"] + against["profit"])
    assert r["you"] == pytest.approx(10_000 + r["picks"] + r["own"])
    only = account(orders=[order(own=True, why="Just a view")])
    reading = {"Gold": simple.now(world()[0]["Gold"].daily, "Gold")}
    assert paper.undecided(reading, only) == ["Gold"]                                                    # your own trade doesn't answer the rule's
    assert paper.own_idea("Gold", paper.results(m, only, now))["why"] == "Just a view" and paper.own_idea("Gold", r)["side"] == 1


def test_a_split_or_a_dividend_doesnt_look_like_a_loss():
    m, now = world()
    a = account(orders=[order(market="Tesla", out="2027-01-05T10:00Z"), order(market="Tesla", own=True, why="Long term")])
    before = paper.results({"Tesla": m["Gold"]}, a, now)
    split = {"Tesla": paper.Market(m["Gold"].daily / 10, m["Gold"].bars / 10)}                           # ten for one, so every price is rewritten
    after = paper.results(split, a, now)
    assert not after["changed"] and after["you"] == pytest.approx(before["you"], abs=.01) and after["rule"] == pytest.approx(before["rule"], abs=.01)
    assert all(len(kept) == 4 for kept in a["fills"].values())
    futures = account(orders=[order()])
    paper.results(m, futures, now)
    assert all(len(kept) == 2 for kept in futures["fills"].values())                                     # futures don't split


def test_a_share_you_add_joins_both_from_then():
    m, now = world()
    a = account(extra={"Pfizer": {"ticker": "PFE", "added": "2027-01-05T10:00:00+00:00"}})
    assert paper.tickers(a)["Pfizer"] == "PFE" and "Pfizer" in paper.markets_in(a)["Equities"] and "Pfizer" not in paper.markets_in(None)["Equities"]
    r = paper.results({"Pfizer": m["Gold"]}, a, now)
    assert r["rule_trades"][0]["in"][0] == pd.Timestamp("2027-01-05T10:00Z") and "Moderna" in r["missing"] and "Pfizer" not in r["missing"]
    assert paper.by_kind(r)[1]["rule"] == pytest.approx(r["rule"] - 10_000)


def test_a_share_you_add_is_fetched_on_its_own(monkeypatch):
    import streamlit as st
    from terminal import feeds, live
    st.cache_data.clear(), st.cache_resource.clear()
    asked, days = [], pd.bdate_range(end="2026-12-24", periods=700)
    monkeypatch.setattr(feeds, "yahoo", lambda t, *a: asked.append(list(t)) or pd.DataFrame({x: np.linspace(90, 110, 700) for x in t}, days))
    monkeypatch.setattr(feeds, "intraday", lambda t, *a: {})
    now = pd.Timestamp("2026-12-27T15:00Z")
    first = live.paper_markets(paper.MARKETS, now)
    second = live.paper_markets(paper.MARKETS | {"Pfizer": "PFE"}, now)
    assert len(first) == 36 and set(second) - set(first) == {"Pfizer"} and asked[0] == list(paper.MARKETS.values()) and asked[-1] == ["PFE"]
    assert len(asked) == 3 and "GCG27.CMX" in asked[1]                    # the real contracts are fetched once, together, and not again for the share
    st.cache_data.clear(), st.cache_resource.clear()


def test_the_rule_stays_out_of_shares_you_only_had_an_idea_about():
    m, now = world()
    a = account()
    paper.add(a, "Pfizer", "PFE", pd.Timestamp("2026-12-28T10:00Z"), rule=False)
    a["orders"].append(order(market="Pfizer", own=True, why="Just a view"))
    r = paper.results({"Pfizer": m["Gold"]}, a, now)
    reading = simple.now(m["Gold"].daily, "Pfizer")
    assert not r["rule_trades"] and r["own"] and paper.standing("Pfizer", reading, a, r)[0] == "Own only" and not paper.undecided({"Pfizer": reading}, a)
    paper.add(a, "Pfizer", "PFE", pd.Timestamp("2027-01-05T10:00Z"))                                     # now you take the rule's trade too
    a["orders"].append(order(market="Pfizer", made="2027-01-05T10:00:00+00:00"))
    r = paper.results({"Pfizer": m["Gold"]}, a, now)
    assert r["rule_trades"][0]["in"] == next(t for t in r["yours"] if not t.get("own"))["in"]            # at the same price
    paper.add(a, "Pfizer", "PFE", pd.Timestamp("2027-01-06T10:00Z"), rule=False)
    assert a["extra"]["Pfizer"] == {"ticker": "PFE", "added": "2027-01-05T10:00:00+00:00", "rule": True}


def test_a_share_with_no_signal_yet():
    m, now = world()
    flat = paper.Market(pd.Series(100 + np.tile([0, 1.0], 350), pd.bdate_range(end="2027-01-06", periods=700)), m["Gold"].bars)
    reading = simple.now(flat.daily, "Moderna")
    r = paper.results({"Moderna": flat}, account(), now)
    assert reading["side"] == 0 and not r["rule_trades"] and paper.standing("Moderna", reading, account(), r) == ("No signal", None) and not paper.undecided({"Moderna": reading}, account())


def test_past_signals_match_the_rules_own_trades():
    price = world(jump="2026-12-30")[0]["Gold"].daily
    past, real = simple.past(price), simple.trades(price, simple.side(price).to_numpy())
    assert [x["since"] for x in past if x["made"] is not None] == [price.index[t["seen"]] for t in real] and past[-1]["until"] is None
    for x, t in zip(past, real):
        assert x["side"] == t["side"] and x["made"] == pytest.approx(t["side"] * (price.iloc[t["leave"]] / price.iloc[t["enter"]] - 1) * 100)
    assert past[0]["vague"] or price.index.get_loc(past[0]["since"]) > simple.LOOKBACK


def test_a_bigger_trade_and_what_the_size_did():
    m, now = world()
    one, two = (paper.results(m, account(orders=[order(**k)]), now) for k in ({}, {"size": 2.0}))
    a, b = one["yours"][0], two["yours"][0]
    assert b["pounds"] == pytest.approx(2 * a["pounds"]) and b["profit"] + 2 == pytest.approx(2 * (a["profit"] + 2))               # the fee doesn't double
    assert two["rule"] == one["rule"] and b["normal"] == pytest.approx(a["profit"]) and one["sizing"] == 0
    assert two["judgement"] == pytest.approx(one["judgement"]) == pytest.approx(0) and two["sizing"] == pytest.approx(b["profit"] - a["profit"])
    assert two["you"] - two["rule"] == pytest.approx(two["judgement"] + two["sizing"])
    own = paper.results(m, account(orders=[order(size=.5, own=True, why="x")]), now)
    assert own["you"] - own["rule"] == pytest.approx(own["judgement"] + own["sizing"] + own["yours"][0]["normal"])


def test_take_profit_needs_the_same_move_at_any_size():
    m, now = world(up="2026-12-30")
    a, b = (paper.results(m, account(orders=[order(size=n)], target=500), now)["yours"][0] for n in (1.0, 3.0))
    assert a["status"] == b["status"] == "Closed" and a["out"] == b["out"]


def test_the_rule_says_nothing_about_something_new():
    m, now = world()
    old = m["Gold"]
    for closes in (25, 400, paper.ENOUGH_DAYS - 1):
        x = paper.Market(old.daily.iloc[-closes:], old.bars)
        r = paper.reading("Gold", x, account())
        assert x.new and r["side"] == 0 and paper.undecided({"Gold": r}, account()) == []
    x = paper.Market(old.daily.iloc[-paper.ENOUGH_DAYS:], old.bars)
    r, plain = paper.reading("Gold", x, account()), simple.now(x.daily, "Gold", .5, 0.0)
    assert not x.new and {k: r[k] for k in plain} == plain


def turned(when, now="2027-01-08T15:02Z"):
    """A long rise that has a big fall on one day, so the year is suddenly against it but not by enough for a sell."""
    m, now = world(now=now)
    d = m["Gold"].daily
    year = d.shift(252)
    fall = float(d[pd.Timestamp(when)] / year[pd.Timestamp(when)]) * 1.03
    return {"Gold": paper.Market(d.where(d.index < when, d / fall), m["Gold"].bars)}, now


def test_the_recheck_changes_the_score_and_not_the_rule():
    m, now = turned("2026-12-30")
    a = account(orders=[order()], line=1.4)
    r = paper.results(m, a, now)
    t, readings = r["rule_trades"][0], {"Gold": paper.reading("Gold", m["Gold"], a)}
    assert readings["Gold"]["health"] in (simple.GONE, simple.FLIPPED) and readings["Gold"]["gone"] == pd.Timestamp("2026-12-30")
    assert t["status"] == r["yours"][0]["status"] == "Open" and r["you"] == pytest.approx(r["rule"])                  # nobody is taken out
    out = paper.results(m, account(orders=[order(out="2026-12-30T23:00Z")], line=1.4), now)["yours"][0]
    assert r["stopped"] == 1 and r["checked"] == pytest.approx(out["profit"])                                         # out at the close it went
    assert [x for x, _ in paper.fading(readings, a, r)] == ["Gold"]
    assert paper.fading(readings, account(line=1.4), paper.results(m, account(line=1.4), now)) == []                  # not in it
    m, now = turned("2026-12-23")                                                                                    # gone before the account opened
    r = paper.results(m, a, now)
    assert r["stopped"] == 1 and r["checked"] == 0
    m, now = world()
    r = paper.results(m, account(), now)
    assert r["stopped"] == 0 and r["checked"] == pytest.approx(r["rule"] - 10_000)


def values(moves, start="2026-12-28") -> pd.Series:
    """An account's value at 10pm each trading day."""
    return pd.Series(10_000 + np.cumsum(moves), pd.bdate_range(start, periods=len(moves), tz="UTC") + pd.Timedelta(hours=22))


def test_the_sharpe_ratio_by_hand():
    moves = np.random.default_rng(3).normal(5, 40, 300)
    v = values(moves)
    now = v.index[-1] + pd.Timedelta(hours=2)
    s = paper.sharpe(v, 10_000, now)
    assert s["days"] == 300 and s["sharpe"] == pytest.approx(moves.mean() / moves.std(ddof=1) * 252 ** .5)
    assert s["high"] - s["low"] == pytest.approx(2 * 1.96 * (252 / 300) ** .5) and s["years"] == pytest.approx((1.96 / s["sharpe"]) ** 2)
    assert paper.sharpe(v, 10_000, v.index[-1] + pd.Timedelta(minutes=5))["days"] == 299                      # today isn't over
    assert paper.sharpe(values(moves[:20]), 10_000, pd.Timestamp("2027-01-22T23:30Z")) == {"days": 20, "sharpe": None, "low": None, "high": None, "years": None}
    assert paper.sharpe(values(np.zeros(60)), 10_000, now)["sharpe"] is None                                  # never traded


def test_sharpe_counts_quiet_days_and_ignores_weekends():
    v = values([10.0, -5.0] * 20).iloc[[0, 1, *range(5, 40)]]                                                # three days nobody opened the page
    weekend = pd.Series([v.iloc[1]], [pd.Timestamp("2027-01-02T12:00Z")])
    now = v.index[-1] + pd.Timedelta(hours=2)
    s = paper.sharpe(pd.concat([v, weekend]).sort_index(), 10_000, now)
    assert s["days"] == 40 and s["sharpe"] is not None


def test_results_carry_the_new_readings():
    m, now = world()
    a = account(orders=[order()])
    r, reading = paper.results(m, a, now), paper.reading("Gold", m["Gold"], a)
    assert set(r["sharpe"]) == {"you", "rule"} and r["sharpe"]["you"]["sharpe"] is None and paper.record(a, r, now)["sharpe"] == {"you": None, "rule": None}
    assert reading["warning"] is None and 0 < reading["wild"] < 1.5 and reading["shape"]["word"] == "Steady"
