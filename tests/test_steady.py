"""Steady risk and the new exit: no peeking, the money adds up, and the fast way of doing it gives the same pounds. Made-up prices, apart from one total we already knew."""
import json

import numpy as np
import pandas as pd
import pytest

from algo_lab import simple, steady

ALL = list(steady.VERSIONS.values())


def series(r, start="2001-01-02") -> pd.Series:
    return pd.Series(100 * np.exp(np.cumsum(r)), pd.bdate_range(start, periods=len(r)))


def wild(days=2500, seed=0) -> pd.Series:
    """Drifts up and down, with calm and busy stretches, so there are plenty of signals and sizes to change."""
    rng = np.random.default_rng(seed)
    drift = np.repeat(rng.normal(0, .0008, days // 100 + 1), 100)[:days]
    return series(drift + rng.normal(0, 1, days) * np.repeat(rng.uniform(.004, .03, days // 50 + 1), 50)[:days])


@pytest.mark.parametrize("risk,new", ALL)
def test_it_never_uses_the_future(risk, new):
    p = wild()
    for cut in (1500, 1507, 1519):
        changed = p.copy()
        changed.iloc[cut:] *= np.linspace(1.5, 3, len(p) - cut)
        a, b = steady.side(p, new), steady.side(changed, new)
        assert a.iloc[:cut].equals(b.iloc[:cut]) and a.iloc[:cut].any()
        assert steady.daily(p, a, risk).iloc[:cut].equals(steady.daily(changed, b, risk).iloc[:cut])


def test_with_both_off_its_the_old_rule_to_the_penny():
    for seed in range(5):
        p = wild(seed=seed)
        sides = steady.side(p, False)
        assert sides.equals(simple.side(p))
        old, new = simple.daily(p, simple.trades(p, sides.to_numpy())), steady.daily(p, sides, False)
        assert len(simple.trades(p, sides.to_numpy())) > 2 and np.allclose(old, new, atol=1e-8, rtol=0)


def test_the_old_rule_still_gives_its_stored_result():
    from terminal import feeds
    stored = json.loads((feeds.DATA / "simple_test.json").read_text())["build"]["total"]
    assert sum(steady.daily(p, steady.side(p, False), False).sum() for p in feeds.simple_prices().values()) == pytest.approx(stored)


def test_the_new_exit_one_close_at_a_time():
    outs = 0
    for seed in range(8):
        p = wild(seed=seed)
        s, v, now, by_hand = simple.strength(p).to_numpy(), p.to_numpy(), 0.0, []
        for t in range(len(p)):
            if s[t] >= simple.LINE:
                now = 1.0
            elif s[t] <= -simple.LINE:
                now = -1.0
            elif now and now * np.log(v[t] / v[t - 252]) <= 0:
                now = 0.0
                outs += 1
            by_hand.append(now)
        assert steady.side(p, True).tolist() == by_hand
    assert outs > 8


@pytest.mark.parametrize("way", [1, -1])
def test_it_gets_out_when_the_year_turns_and_can_get_back_in_the_same_way(way):
    step = np.repeat([.002, -.002, .002], [400, 130, 500]) + np.tile([.003, -.003], 515)
    p = series(way * step)
    sides = steady.side(p, True).to_numpy()
    runs = sides[np.flatnonzero(np.diff(sides, prepend=9))].tolist()
    assert runs == [0, way, 0, way] and set(simple.side(p).to_numpy()) == {0, way}              # the old rule never gets out
    out = np.flatnonzero((sides[1:] == 0) & (sides[:-1] != 0))[0] + 1
    year = way * np.log(p / p.shift(252)).to_numpy()
    assert year[out] <= 0 < year[out - 1]
    found = steady.trades(p, sides, False)
    assert found[0]["leave"] == out + 1 and (steady.daily(p, sides, False).iloc[out + 2:found[1]["enter"]] == 0).all()


def test_steady_risk_by_hand(monkeypatch):
    """Four months of prices with a made-up normal month, so every size can be worked out on paper."""
    days = pd.bdate_range("2001-01-01", "2001-04-30")
    p = pd.Series(100.0, days)
    jan, feb, mar = (days.get_loc(d) for d in ("2001-01-31", "2001-02-28", "2001-03-30"))
    p.iloc[11:] = 120.0
    p.iloc[feb:] = 130.0
    p.iloc[feb + 1:] = 125.0
    usual = np.full(len(p), .10)                                  # so a trade should be worth 10,000
    usual[jan], usual[feb], usual[mar] = .10, .05, .049           # then 10,000, 20,000 and 20,408
    monkeypatch.setattr(simple, "normal_month", lambda price: usual)
    sides = np.where(np.arange(len(p)) >= 9, 1.0, 0.0)            # in at 100 on day 10 with 100 units
    t, = steady.trades(p, sides, True)
    assert t["enter"] == 10 and t["resized"] == [feb + 1]         # January is 20% out, February 35%, March 2%
    made = steady.daily(p, sides, True)
    assert made.iloc[10] == pytest.approx(-5) and made.iloc[11] == pytest.approx(2000) and made.iloc[feb] == pytest.approx(1000)
    assert made.iloc[feb + 1] == pytest.approx(-500 - simple.COST * (20_000 - 100 * 125))
    assert made.iloc[-1] == pytest.approx(-10) and made.sum() == pytest.approx(t["made"]) == pytest.approx(2000 + 1000 - 500 - 5 - 3.75 - 10)
    assert steady.daily(p, sides, False).sum() == pytest.approx(2500 - 5 - 6.25)


def test_when_a_size_can_change(monkeypatch):
    days = pd.bdate_range("2001-01-01", "2001-03-01")             # the final day is the first of March
    p, usual = pd.Series(100.0, days), np.full(len(days), .10)
    jan, feb = days.get_loc("2001-01-31"), days.get_loc("2001-02-28")
    monkeypatch.setattr(simple, "normal_month", lambda price: usual)
    resized = lambda sides: [d for t in steady.trades(p, sides, True) for d in t["resized"]]
    day = np.arange(len(p))
    usual[jan] = .05
    assert resized((day >= jan - 1) * 1.0) == [jan + 1]           # traded at January's last close, so it counts
    assert resized((day >= jan) * 1.0) == []                      # only traded the day after
    assert resized(((day >= 5) & (day < jan)) * 1.0) == []        # getting out at the next close anyway
    assert resized(np.where(day < 5, 0.0, np.where(day < jan + 1, 1.0, -1.0))) == [jan + 1]
    usual[:] = .10
    usual[feb] = .05
    assert resized((day >= 5) * 1.0) == []                        # the next close is the final one, where everything is closed
    usual[feb], usual[-1] = .10, .05
    assert resized((day >= 5) * 1.0) == [] and steady.month_ends(days).tolist() == [jan, feb]


def test_sizes_only_change_after_a_month_end_and_only_when_far_enough_out():
    p = wild(seed=4)
    usual, v, seen = simple.normal_month(p), p.to_numpy(), 0
    month = p.index.to_period("M")
    for t in steady.trades(p, steady.side(p, False), True):
        units = t["size"] / v[t["enter"]]
        for m in range(t["enter"], t["leave"] - 1):
            due = month[m] != month[m + 1] and abs(units * v[m] * usual[m] / simple.WORTH - 1) > .25
            assert (m + 1 in t["resized"]) == due
            if due:
                units, seen = simple.WORTH / usual[m] / v[m + 1], seen + 1
    assert seen > 10


@pytest.mark.parametrize("risk,new", ALL)
def test_profit_is_what_the_position_gained_less_costs(risk, new):
    """Kept as cash and units, buying and selling at each close, and never told what the profit was."""
    p = wild(seed=6)
    sides, v, usual, month = steady.side(p, new).to_numpy(), p.to_numpy(), simple.normal_month(p), p.index.to_period("M")
    cash, units, worth, last = 0.0, 0.0, [], len(p) - 1
    for t in range(len(p)):
        want = units
        if t == last:
            want = 0.0
        elif t and sides[t - 1] != (sides[t - 2] if t > 1 else 0):
            want = sides[t - 1] * simple.WORTH / usual[t - 1] / v[t]
        elif risk and t > 1 and units and month[t] != month[t - 1] and abs(abs(units) * v[t - 1] * usual[t - 1] / simple.WORTH - 1) > .25:
            want = np.sign(units) * simple.WORTH / usual[t - 1] / v[t]
        traded = (want - units) * v[t]
        cash, units = cash - traded - simple.COST * abs(traded), want
        worth.append(cash + units * v[t])
    assert np.allclose(np.cumsum(steady.daily(p, sides, risk)), worth, atol=1e-6, rtol=0) and abs(worth[-1]) > 100


@pytest.mark.parametrize("risk,new", ALL)
def test_the_fast_way_gives_the_same_pounds(risk, new):
    for seed, days in ((1, 2500), (2, 2011), (3, 1207)):
        p = wild(days, seed)
        sides, old = steady.side(p, new).to_numpy(), steady.side(p, False).to_numpy()
        first = int(np.argmax(old != 0))
        shifts = np.r_[0, 1, 2, len(p) - first - 1, np.random.default_rng(seed).integers(1, len(p) - first, 30)]
        rows = steady.moved(sides, first, shifts)
        for row, shift in zip(rows, shifts):
            by_hand = sides.copy()
            by_hand[first:] = np.roll(sides[first:], shift)
            assert (row == by_hand).all()
        slow = [steady.daily(p, row, risk) for row in rows]
        assert np.allclose(steady.many(p, rows, risk), slow, atol=1e-7, rtol=0)
        months = pd.period_range(p.index[252], p.index[-1] + pd.Timedelta(days=90), freq="M")
        by = [x.groupby(x.index.to_period("M")).sum().reindex(months, fill_value=0) for x in slow]
        assert np.allclose(steady.by_month(p, rows, risk, months), by, atol=1e-7, rtol=0)


def test_the_fast_way_copes_with_short_trades_and_stuck_prices():
    rng = np.random.default_rng(5)
    p = wild(800, 8)
    p.iloc[300:420] = p.iloc[300]                                 # no normal month here, so no trade can be sized
    rows = np.repeat(rng.choice([-1.0, 0.0, 1.0], (40, 400)), 2, axis=1)
    rows[:20] = rng.choice([-1.0, 0.0, 1.0], (20, 800))           # changes its mind nearly every day, up to the last one
    for risk in (False, True):
        assert np.allclose(steady.many(p, rows, risk), [steady.daily(p, row, risk) for row in rows], atol=1e-7, rtol=0)


def test_the_random_versions_are_the_best_of_four_moved_together():
    prices = {"a": wild(1500, 1), "b": wild(1300, 2)}
    months = pd.period_range(prices["a"].index[252], max(p.index[-1] for p in prices.values()), freq="M")
    rng, totals = np.random.default_rng(7), [[0, 0, 0, 0] for _ in range(6)]
    for p in prices.values():
        first = int(np.argmax(simple.side(p).to_numpy() != 0))
        for n, shift in enumerate(simple.fair_shifts(len(p) - first, rng, 6)):
            for k, (risk, new) in enumerate(ALL):
                made = steady.daily(p, steady.moved(steady.side(p, new).to_numpy(), first, [shift])[0], risk)
                totals[n][k] = totals[n][k] + made.groupby(made.index.to_period("M")).sum().reindex(months, fill_value=0)
    by_hand = [max(x.mean() / x.std() * np.sqrt(12) for x in four) for four in totals]
    assert steady.random_bests(prices, months, 6, 7) == pytest.approx(by_hand)


def test_resampling_quarters():
    months = pd.period_range("2001-02", "2010-12", freq="M")      # the first quarter is two months
    rng = np.random.default_rng(2)
    base = rng.normal(0, 100, len(months))
    f = pd.DataFrame({"Old rule": base, "Steady risk": base * 3, "New exit": base + 60, "Both": rng.normal(0, 100, len(months))}, months)
    luck, changes = steady.resample(f, "New exit", 300, 4)
    quarter = months.asfreq("Q")
    names, sums = quarter.unique(), f.groupby(quarter).sum()
    fair, real, hits, gaps = sums - sums.mean(), sums["New exit"].mean() / sums["New exit"].std(), 0, []
    for pick in np.random.default_rng(4).integers(len(names), size=(300, len(names))):
        drawn = fair.iloc[pick]
        hits += (drawn.mean() / drawn.std()).max() >= real
        each = pd.concat([f[quarter == names[k]] for k in pick])
        s = each.mean() / each.std() * np.sqrt(12)
        gaps.append(s["New exit"] - s["Old rule"])
    assert luck == hits / 300 and [changes["New exit"]["low"], changes["New exit"]["high"]] == pytest.approx(np.percentile(gaps, [2.5, 97.5]).tolist())
    assert changes["Steady risk"] == pytest.approx({"added": 0, "low": 0, "high": 0}, abs=1e-9) and changes["New exit"]["low"] > 0 and "Old rule" not in changes


def test_the_summary_adds_up():
    prices = {"a": wild(1500, 1), "b": wild(1300, 2)}
    r = steady.run(prices, sets=0, draws=200)
    assert list(r["versions"]) == list(steady.VERSIONS) and "beats" not in r and r["to"] == str(prices["a"].index[-1].date())
    assert r["winner"] == max(r["versions"], key=lambda v: r["versions"][v]["sharpe"])
    months = pd.period_range(prices["a"].index[252], prices["a"].index[-1], freq="M")
    assert r["years"] == len(months) / 12
    for name, (risk, new) in steady.VERSIONS.items():
        v = r["versions"][name]
        total = pd.concat([steady.daily(p, steady.side(p, new), risk) for p in prices.values()], axis=1).fillna(0).sum(axis=1)
        month = total.groupby(total.index.to_period("M")).sum().reindex(months, fill_value=0)
        assert v["total"] == pytest.approx(total.sum()) == pytest.approx(sum(v["markets"].values())) and v["sharpe"] == pytest.approx(month.mean() / month.std() * np.sqrt(12))
        assert (v["resized"] > 0) == risk and v["fall"] <= 0
    old = simple.run(prices, sets=0)
    assert all(r["versions"]["Old rule"][k] == pytest.approx(old[k]) for k in ("total", "trades", "won", "fall", "best5"))
    json.dumps(r)


def test_noise_fails_and_a_real_trend_passes():
    way = np.repeat(np.random.default_rng(9).choice([-1, 1], 10), 300)
    trending = {str(k): series(way * .002 + np.random.default_rng(k).normal(0, .01, 3000)) for k in range(4)}
    noise = {str(k): series(np.random.default_rng(k).normal(0, .01, 2500)) for k in range(4)}
    assert steady.passed(steady.run(trending, sets=200, draws=2000)) and not steady.passed(steady.run(noise, sets=200, draws=2000))


def test_all_three_parts_have_to_pass():
    good = {"versions": {"Both": {"total": 1.0}}, "winner": "Both", "beats": .95, "luck": .049}
    assert steady.passed(good)
    assert not any(steady.passed(good | bad) for bad in ({"versions": {"Both": {"total": 0.0}}}, {"beats": .949}, {"luck": .05}))


def test_the_same_seed_gives_the_same_answer():
    prices = {"a": wild(1200, 1), "b": wild(1100, 2)}
    a, b, c = (steady.run(prices, sets=50, draws=200, seed=s) for s in (1, 1, 2))
    assert a == b and a["fake"] != c["fake"] and a["versions"] == c["versions"]


def test_the_twenty_markets():
    markets = [m for kind in steady.KINDS.values() for m in kind]
    assert len(markets) == len(set(markets)) == 20
