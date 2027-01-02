"""Dips with the trend: it buys and sells what the rules say, the money adds up, and it can't see ahead."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import crowd, dips, simple


def market(seed=0, companies=60, days=1100, bounce=0.0, trend=0.0):
    """Made-up companies in three sectors. bounce is how much of each quiet week's gap comes back over the next one."""
    rng, when = np.random.default_rng(seed), pd.bdate_range("2009-06-01", periods=days)
    names = [f"C{k}" for k in range(companies)]
    sector = pd.Series([f"S{k % 3}" for k in range(companies)], names)
    own = rng.normal(0, .015, (days, companies)) + trend * .015 * rng.choice([-1, 1], companies)
    if bounce:
        for i in range(5, days):                                    # the days start on a Monday
            own[i] -= bounce / 5 * own[i // 5 * 5 - 5:i // 5 * 5].sum(axis=0)
    wider = rng.normal(0, .01, (days, 1)) + rng.normal(0, .006, (days, 3))[:, [k % 3 for k in range(companies)]]
    close = pd.DataFrame(50 * np.exp(np.cumsum(own + wider, axis=0)), when, names)
    opens = close.shift(1).fillna(50) * np.exp(rng.normal(0, .002, (days, companies)))
    filed = pd.DataFrame(rng.random((days, companies)) < .03, when, names)
    size = pd.DataFrame([["big" if k % 2 else "smaller" for k in range(companies)]] * days, when, names)
    return {"open": opens, "close": close, "filed": filed, "allowed": pd.DataFrame(True, when, names), "size": size, "sector": sector}


def test_one_trade_at_a_time_gives_the_same_money():
    t = market(1)
    w, r = dips.table(t), np.log(t["close"]).diff()
    days, side, made = t["close"].index, dips.sides(w), dips.weekly(w, dips.sides(w))
    gap = pd.DataFrame({c: r[c] - r[t["sector"].index[t["sector"] == t["sector"][c]]].mean(axis=1) for c in r})
    assert (side != 0).sum() > 30
    for k in np.flatnonzero((side != 0).any(axis=1)):
        end, total = days.get_loc(w["day"][k]), 0.0
        nxt = days.get_loc(w["day"][k + 1]) if k + 1 < len(side) else end + 5
        for j in np.flatnonzero(side[k]):
            c, way = t["close"].columns[j], side[k, j]
            week, usual = gap[c].iloc[end - 4:end + 1], gap[c].iloc[end - 64:end - 4].std()
            year = r[c].iloc[end - 4 - 252:end - 4]
            assert -way * week.sum() / (usual * 5 ** .5) >= 1.5 and way * year.sum() / (year.std() * 252 ** .5) >= .5
            assert not t["filed"][c].iloc[end - 5:end + 1].any() and week.abs().max() < 3.5 * usual
            a, b = t["open"].iloc[end + 1], t["open"].iloc[nxt + 1]
            peers = (b / a - 1)[t["sector"] == t["sector"][c]].mean()
            size, kind = 1000 / (gap[c].iloc[end - 59:end + 1].std() * 21 ** .5), t["size"][c].iloc[0]
            lend = crowd.BORROW[kind] * (days[nxt + 1] - days[end + 1]).days / 365 if way < 0 else 0
            total += size * (way * (b[c] / a[c] - 1 - peers) - 2 * (crowd.COST[kind] + .0002) - lend)
        assert made[k] == pytest.approx(total * min(1, 30 / (side[k] != 0).sum()))


def test_nothing_uses_the_future():
    t = market(2)
    later = {k: v.copy() for k, v in t.items()}
    later["close"].iloc[800:] *= 1.7
    later["open"].iloc[800:] *= .6
    later["filed"].iloc[800:] = True
    a, b = dips.table(t), dips.table(later)
    early = a["day"] < t["close"].index[799]
    assert early.sum() > 50 and (dips.sides(a)[early] == dips.sides(b)[early]).all()


def test_companies_not_in_the_index_are_left_out():
    t = market(3)
    t["allowed"].iloc[:, :20] = False
    w = dips.table(t)
    assert not dips.sides(w, False)[:, :20].any() and dips.sides(w, False)[:, 20:].any()


def test_news_and_the_year_both_cut_trades():
    w = dips.table(market(4))
    joined, plain = dips.sides(w), dips.sides(w, False)
    assert (plain[joined != 0] == joined[joined != 0]).all() and (joined != 0).sum() < (plain != 0).sum()
    assert w["quiet"][plain != 0].all() and not w["quiet"][dips.sides(w, False, quiet=False) != 0].any()


def test_a_crowded_week_is_scaled_down():
    w = dips.table(market(5))
    side = np.where(w["ok"], 1.0, 0.0)
    assert (side != 0).sum(axis=1).max() > 30
    assert dips.weekly(w, side) == pytest.approx(np.where(side > 0, dips.worth(w)[0], 0).sum(axis=1) * np.minimum(1, 30 / np.maximum((side != 0).sum(axis=1), 1)))


def test_random_versions_keep_the_week_sector_side_and_year():
    w = dips.table(market(6))
    side = dips.sides(w)
    flat = w | {"made": np.zeros_like(w["made"])}
    got = dips.random_ones(flat, side, True, 50)
    assert ((got == 0) == (side == 0).all(axis=1)).all() and (got <= 0).all()                # only the costs are left
    for way in (1, -1):                                                                      # never picks one with the wrong year
        wrong = w | {"made": np.where(way * w["strength"] >= simple.LINE, 0.0, -1e6 * way), "size": np.where(w["ok"], 1.0, 0)}
        assert dips.random_ones(wrong, np.where(side == way, side, 0), True, 50).min() > -100


def test_real_bounces_pass_and_noise_fails():
    def verdict(bounce, seed):
        w = dips.table(market(seed, 90, 1500, bounce, .03))
        return dips.passed(dips.test(w, True, sets=200, draws=2000), {"sharpe": -9})
    assert verdict(.9, 7) and not verdict(0, 8)


def test_bad_opens_are_replaced():
    days = pd.bdate_range("2020-01-01", periods=4)
    close = pd.DataFrame({"a": [10, 10, 10, 5.0]}, days)
    opens = pd.DataFrame({"a": [10, 15, np.nan, 5.1]}, days)
    assert dips.clean_open(opens, close)["a"].tolist() == [10, 10, 10, 5.1]


def test_passing_needs_all_four():
    ok, plain = {"total": 1, "beats": .95, "luck": .049, "sharpe": 1.0}, {"sharpe": .9}
    assert dips.passed(ok, plain)
    for worse in ({"total": 0}, {"beats": .94}, {"luck": .05}, {"sharpe": .9}):
        assert not dips.passed(ok | worse, plain)
