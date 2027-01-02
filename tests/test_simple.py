"""Simple momentum: no peeking, the money adds up, and the game scores fairly."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import simple


def walk(days=1500, seed=0, drift=0.0):
    r = np.random.default_rng(seed).normal(drift, 0.01, days)
    return pd.Series(100 * np.exp(np.cumsum(r)), pd.bdate_range("2005-01-03", periods=days))


def test_the_rule_never_uses_the_future():
    p = walk()
    changed = p.copy()
    changed.iloc[1000:] *= np.linspace(1, 3, 500)
    assert simple.side(p).iloc[:1000].equals(simple.side(changed).iloc[:1000])


def test_it_buys_rises_sells_falls_and_waits_in_between():
    p = walk()
    s, sides = simple.strength(p), simple.side(p)
    assert (sides[s >= simple.LINE] == 1).all() and (sides[s <= -simple.LINE] == -1).all() and (sides.iloc[:simple.LOOKBACK] == 0).all()
    middle = s.abs() < simple.LINE
    assert (sides[middle] == sides.shift(1)[middle]).all()


def test_trades_happen_the_day_after_and_match_the_daily_money():
    p = walk(seed=3)
    sides = simple.side(p).to_numpy()
    found = simple.trades(p, sides)
    assert len(found) > 2 and simple.daily(p, found).sum() == pytest.approx(sum(t["made"] for t in found))
    for a, b in zip(found, found[1:]):
        assert a["enter"] == a["seen"] + 1 and a["leave"] == b["enter"] and a["side"] == -b["side"]
    t, v = found[0], p.to_numpy()
    by_hand = t["size"] * t["side"] * (v[t["leave"]] / v[t["enter"]] - 1)
    assert by_hand - t["made"] == pytest.approx(t["size"] * simple.COST * (1 + v[t["leave"]] / v[t["enter"]]))


def test_random_versions_cant_see_the_future():
    """Until January 2027 they could be moved a little earlier, so a trade was on during the move that caused it."""
    far = simple.fair_shifts(1000, np.random.default_rng(1), 20_000)
    assert far.min() == simple.LOOKBACK + 1 and 1000 - far.max() == simple.LOOKBACK + simple.QUICK + 1
    rng, made = np.random.default_rng(5), []
    for k in range(60):
        p = walk(3000, 100 + k)
        made.append(simple.shifted(p, simple.side(p).to_numpy(), rng))
    assert abs(np.mean(made)) < 3 * np.std(made) / 60 ** .5                       # nothing to find, so nothing made. It used to be thousands a market


def test_noise_fails_and_a_real_trend_passes():
    noise = simple.run({str(k): walk(2500, k) for k in range(4)}, sets=200)
    rng = np.random.default_rng(9)
    way = np.repeat(rng.choice([-1, 1], 10), 500)
    trending = {str(k): pd.Series(100 * np.exp(np.cumsum(way * .002 + rng.normal(0, .01, 5000))), pd.bdate_range("1994-01-03", periods=5000)) for k in range(4)}
    assert not simple.passed(noise) and simple.passed(simple.run(trending, sets=200))


def case(price, side=1.0):
    return {"price": price, "side": side, "size": 1000.0, "enter": 1, "leave": len(price) - 1}


def test_your_version_of_a_trade():
    c = case([100, 100, 110, 120, 90])
    cost = lambda end: 1000 * simple.COST * (1 + end)
    assert simple.yours(c, False, None) == 0
    assert simple.yours(c, True, None) == pytest.approx(-100 - cost(.9))
    assert simple.yours(c, True, 2) == pytest.approx(200 - cost(1.2))              # pressed on day 2, out at the close of day 3
    assert simple.yours(c, True, 9) == simple.yours(c, True, None)                 # never later than the rule


def test_scores_split_picking_from_getting_out():
    calls = [{"rule": r, "took": t, "you": y} for r, t, y in ((100, True, 150), (-50, False, 0), (80, True, 80), (-90, False, 0), (-60, False, 0), (-10, False, 0))]
    s = simple.scores(calls)
    assert s["you"] == 230 and s["rule"] == -30 and s["exits"] == 50 and s["taken"] == 90 and s["skipped"] == pytest.approx(-52.5)
    assert 0.85 < s["beats"] < 1
    assert simple.scores([{"rule": 5, "took": True, "you": 5}])["beats"] is None


def test_todays_reading():
    p = walk(seed=3)
    t = simple.trades(p, simple.side(p).to_numpy())[1]
    r = simple.now(p.iloc[:t["seen"] + 1], "Gold")
    assert r["age"] == 0 and r["side"] == t["side"] and r["since"] == p.index[t["seen"]]


def test_the_practice_signals_are_fair():
    from terminal import feeds
    cases = feeds.simple_cases()
    assert len(cases) == 128 and max(c["end"] for c in cases) <= "2014-12-31"
    for c in cases:
        assert len(c["price"]) == len(c["strength"]) == c["leave"] + 1 and c["enter"] == c["seen"] + 1 and c["price"][c["seen"]] == 100
        assert c["side"] * c["strength"][c["seen"]] >= simple.LINE - .001 and c["rule"] == pytest.approx(simple.yours(c, True, None), abs=.01)


def test_the_page_never_gives_the_answer_away():
    from terminal import replay
    assert not {"market", "day", "end", "rule"} & set(replay.SHOWN)


def rising_then_flat(days=700, turn=450, side=1.0):
    p = 100 * np.exp(side * np.minimum(np.arange(days), turn) * 0.002)
    price = pd.Series(p)
    return {"price": p.tolist(), "momentum": simple.momentum(price).tolist(), "side": side, "size": 1000.0, "enter": 301, "leave": days - 1}


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_steam_runs_out_three_months_after_a_move_stops(side):
    c = rising_then_flat(side=side)
    s = simple.case_steam(c)
    assert s["state"][449] == simple.BUILDING and s["state"][480] == simple.SLOWING and s["state"][100] is None
    assert simple.ran_out(c) == 450 + simple.QUICK
    assert s["pace"][400] == pytest.approx(side * 0.2 * simple.MONTH, abs=.01)               # 0.2% a day


def test_steam_never_uses_the_future():
    c = rising_then_flat()
    later = c | {"price": c["price"][:400] + [50.0] * 300}
    assert simple.case_steam(c)["state"][:400] == simple.case_steam(later)["state"][:400]


def test_steam_test_rewards_only_good_timing():
    rng = np.random.default_rng(4)

    def one(good):
        turn = int(rng.integers(380, 600))
        drift = np.where(np.arange(800) < turn, .003, -.003 if good else .003)
        p = 100 * np.exp(np.cumsum(drift + rng.normal(0, .002 if good else .02, 800)))
        return {"price": p.tolist(), "momentum": simple.momentum(pd.Series(p)).tolist(), "side": 1.0, "size": 1000.0, "enter": 301, "leave": 799}

    good = simple.steam_test([one(True) for _ in range(20)], runs=200)
    assert good["steam"] > good["rule"] and good["beats"] >= .95 and good["early"] == 20
    trend = simple.steam_test([one(False) for _ in range(20)], runs=200)
    assert trend["steam"] < trend["rule"]


def test_half_the_signals_get_the_steam_reading_and_exits_are_compared():
    shown = [simple.helped(k, 128) for k in range(128)]
    assert sum(shown) == 64 and shown == [simple.helped(k, 128) for k in range(128)]
    call = lambda you, helper, took=True: {"rule": 0, "you": you, "took": took, "helper": helper}
    e = simple.exits([call(100, True), call(300, True), call(-100, False), call(9999, None), call(0, False, False)])
    assert e["with"] == 200 and e["without"] == -100 and (e["n_with"], e["n_without"]) == (2, 1)
    assert simple.exits([call(1, True)]) is None and simple.exits([]) is None


def test_the_sliders():
    from terminal import feeds
    prices, standard = feeds.simple_prices(), feeds.simple_cases()
    assert simple.signals(prices) == standard and max(p.index[-1] for p in prices.values()) <= pd.Timestamp("2014-12-31")
    assert len(simple.signals(prices, 0.2)) > len(standard) > len(simple.signals(prices, 1.2))
    assert simple.LINE in simple.LINES and simple.CUT in simple.CUTS and simple.LINES[-1] == 1.5 and simple.CUTS[-1] == 0.75
    early, late = (simple.what_if(standard, c) for c in (0.5, -0.5))
    assert early["rule"] == late["rule"] == pytest.approx(simple.steam_test(standard, runs=1)["rule"]) and early["steam"] != late["steam"]
    assert all((simple.ran_out(c, 0.5) or 9999) <= (simple.ran_out(c) or 9999) for c in standard)          # a higher cut never warns later
    assert simple.needed(1) == .95 and simple.needed(10) == pytest.approx(.995)
    beats = __import__("json").loads((feeds.DATA / "simple_test.json").read_text())["beats"]
    assert set(beats) == {str(x) for x in simple.LINES}


def test_selling_half():
    c = case([100, 100, 110, 120, 90])
    a, b = simple.halves(c, None, 2)                                                    # half out at 120, the rest left to the rule at 90
    assert a == pytest.approx(simple.yours(c, True, 2) / 2) and b == pytest.approx(simple.yours(c, True, None) / 2)
    assert simple.yours(c, True, None, 2) == pytest.approx(a + b) and simple.yours(c, False, None, 2) == 0
    assert simple.yours(c, True, 1, 2) == pytest.approx(simple.yours(c, True, 1))       # the first half never gets out after the second


def test_take_profit():
    c = case([100, 100, 104, 110, 120, 90])
    assert simple.hit_profit(c, 0) is None and simple.hit_profit(c, 5000) is None
    assert simple.hit_profit(c, 90) == 3 and simple.yours(c, True, 3) == pytest.approx(simple.make(np.array(c["price"]), 1, 1000, 1, 4))
    assert simple.hit_profit(case([100, 100, 100, 200]), 500) is None                   # the rule is getting out at that close anyway
    from terminal import feeds
    off, on = (simple.what_if(feeds.simple_cases(), 0.0, x) for x in (0, 500))
    assert off["profit"] == off["steam"] and on["profit_won"] > off["steam_won"]


def test_a_signal_whose_year_has_turned_is_never_called_strong():
    h = simple.health
    assert h(.56, -.23) == simple.GONE and h(-.1, -.23) == h(0, 0) == simple.FLIPPED           # the first is live cattle on 28 December 2026
    assert simple.reading(.56, -.23) == simple.BUILDING                                        # what it used to say. The game still uses this
    assert (h(2, 1), h(.5, 1), h(-1, 1)) == (simple.BUILDING, simple.SLOWING, simple.OUT)


@pytest.mark.parametrize("way", [1, -1])
def test_the_recheck_says_when_the_momentum_went(way):
    days = pd.bdate_range("2022-01-03", periods=900)
    step = np.where(np.arange(900) < 500, .002, -.0006) + np.random.default_rng(3).normal(0, .004, 900)
    p = pd.Series(100 * np.exp(np.cumsum(way * step)), days)
    r = simple.now(p.iloc[:760], "x", line=4)
    assert r["side"] == way and r["health"] == simple.FLIPPED and r["gone"] is not None
    k = p.index.get_loc(r["gone"])
    year = lambda j: way * (p.iloc[j] / p.iloc[j - 252] - 1)
    assert year(k) <= 0 < year(k - 1) and all(year(j) <= 0 for j in range(k, 760))
    before = simple.now(p.iloc[:k], "x", line=4)
    assert before["gone"] is None and before["health"] not in (simple.GONE, simple.FLIPPED)
