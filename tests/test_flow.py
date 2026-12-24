import math

import numpy as np
import pytest

from terminal import feeds, flow, flow_lab
from terminal.flow import (AVELLANEDA_STOIKOV, BEST, CLIENTS, DESK_LEAN, FIXED, FUTURE, HEDGE_WITH, INDEX, MATCH, NAMES,
                           NET_LIMIT, SAME, SPREAD, Book, Order, Params, as_quotes, hedge_trades, model_quote,
                           normal_day, random_order, win_probability, winners_curse)

MARKET = flow.market_from_history(feeds._stored("gilt_curve.csv"), feeds._stored("swap_curve.csv"))
FLAT = np.zeros(len(NAMES))


def holding(**dv01):
    """A position, for example holding(g30=50_000) for the 30-year gilt."""
    book = FLAT.copy()
    for k, v in dv01.items():
        book[INDEX[f"{k[1:]}Y {'gilt' if k[0] == 'g' else 'swap'}"]] = v
    return book


def order(instrument="10Y gilt", buys=True, size=20.0, informed=False):
    return Order(instrument, buys, size, "Test", "Test", informed)


# ── The market ─────────────────────────────────────────────────────────────

def test_market_uses_real_history():
    assert MARKET.days == 250 and (MARKET.vol > 2).all() and (MARKET.vol < 20).all()
    assert np.linalg.eigvalsh(MARKET.cov).min() > -1e-9
    corr = MARKET.cov / np.outer(MARKET.vol, MARKET.vol)
    assert corr[INDEX["10Y gilt"], FUTURE] > 0.98
    assert corr[INDEX["2Y gilt"], INDEX["30Y gilt"]] < corr[INDEX["10Y gilt"], INDEX["30Y gilt"]]


def test_dv01_matches_repricing_a_bond():
    def price(y, coupon, years):
        half = np.arange(1, 2 * years + 1)
        return (coupon / 2 * (1 + y / 2) ** -half).sum() + 100 * (1 + y / 2) ** (-2 * years)
    for y, years in ((0.05, 10), (0.056, 30)):
        by_hand = (price(y - 0.0001, 100 * y, years) - price(y + 0.0001, 100 * y, years)) / 2 / 100 * 1e6
        assert flow.dv01_per_million(y * 100, years) == pytest.approx(by_hand, rel=1e-4)


# ── Pricing and competition ────────────────────────────────────────────────

def test_avellaneda_stoikov_matches_the_paper():
    # Section 3.3 of the 2008 paper: gamma=0.1, sigma=2, k=1.5, T=1.
    # Its reported average spread is 1.49, the mean of the formula over time.
    spreads = [sum(as_quotes(0, 1, 0.1, 1.5, 4 * (1 - t))) for t in np.linspace(0, 1, 201)]
    assert np.mean(spreads) == pytest.approx(1.49, abs=0.005)
    bid, ask = as_quotes(5, 1, 0.1, 1.5, 4)
    assert (bid - ask) / 2 == pytest.approx(5 * 0.1 * 4)


@pytest.mark.parametrize("rivals", [1, 3, 6])
def test_win_chance_and_curse_match_a_simulated_auction(rivals):
    p, rng, n = Params(rivals=rivals), np.random.default_rng(0), 400_000
    mine = 0.3 + 0.12 * rng.standard_normal(n)
    theirs = 0.43 * (1 + p.rival_spread * rng.standard_normal((rivals, n))) + 0.12 * rng.standard_normal((rivals, n))
    won = mine < theirs.min(0)
    assert win_probability(0.3, 0.43, 0.12, p) == pytest.approx(won.mean(), abs=0.005)
    assert winners_curse(0.3, 0.43, 0.12, p) == pytest.approx((mine[won] - 0.3).mean(), abs=0.002)


def test_more_dealers_means_fewer_wins_and_a_bigger_curse():
    wins = [win_probability(0.3, 0.43, 0.12, Params(rivals=n)) for n in range(1, 7)]
    curse = [winners_curse(0.3, 0.43, 0.12, Params(rivals=n)) for n in range(1, 7)]
    assert (np.diff(wins) < 0).all() and (np.diff(curse) < 0).all() and curse[0] < 0


def test_the_flat_quote_earns_the_most():
    p, i = Params(), INDEX["10Y gilt"]
    q = model_quote(MARKET, i, 15_000, 1, FLAT, False, p, model=FIXED)
    sd, tries = p.mid_error * SPREAD[i], np.linspace(0.02, 1.2, 600)
    same = np.full_like(tries, q.typical)
    earned = win_probability(tries, same, np.full_like(tries, sd), p) * (
        tries + winners_curse(tries, same, np.full_like(tries, sd), p))
    assert tries[np.argmax(earned)] == pytest.approx(float(q.total), abs=0.02)


@pytest.mark.parametrize("model", [AVELLANEDA_STOIKOV, DESK_LEAN])
def test_long_positions_make_buying_dearer_and_selling_cheaper(model):
    p, i = Params(model=model), INDEX["10Y gilt"]
    book = holding(g10=60_000)
    for side, sign in ((1, 1), (-1, -1)):
        flat, long = (model_quote(MARKET, i, 15_000, side, b, False, p).total for b in (FLAT, book))
        assert (long - flat) * sign > 0


def test_the_lean_sees_the_whole_curve():
    """Long 30-years, a dealer pays less for 10-years too, but not by as much."""
    book, p = holding(g30=60_000), Params()
    lean = {n: float(model_quote(MARKET, INDEX[n], 10_000, 1, book, False, p).lean
                     - model_quote(MARKET, INDEX[n], 10_000, 1, FLAT, False, p).lean) for n in ("2Y gilt", "10Y gilt", "30Y gilt")}
    assert 0 < lean["2Y gilt"] < lean["30Y gilt"] and lean["10Y gilt"] > 0
    hedged = holding(g30=60_000, g10=-60_000)      # net DV01 is zero, so the desk lean sees nothing
    assert model_quote(MARKET, INDEX["30Y gilt"], 10_000, 1, hedged, False, Params(model=DESK_LEAN)).lean == 0


def test_funds_pay_more_and_a_view_tilts_the_quote():
    p, i = Params(), INDEX["10Y gilt"]
    plain, fund = (model_quote(MARKET, i, 15_000, 1, FLAT, f, p).total for f in (False, True))
    assert fund - plain == pytest.approx(p.informed_right * p.informed_move_bp)
    keen = model_quote(MARKET, i, 15_000, 1, FLAT, False, p, view=1).total      # expects yields to fall
    assert keen < plain


# ── Hedging ────────────────────────────────────────────────────────────────

def test_least_risk_hedge_really_is_the_least():
    book = holding(g30=40_000, s5=-15_000)
    best = hedge_trades(MARKET.cov, book, "Long gilt future", BEST)
    left = normal_day(MARKET.cov, book + best)
    for nudge in (0.8, 0.95, 1.05, 1.2):
        assert normal_day(MARKET.cov, book + best * nudge) > left
    assert left < normal_day(MARKET.cov, book + hedge_trades(MARKET.cov, book, "Long gilt future", MATCH))
    assert (book + hedge_trades(MARKET.cov, book, SAME) == 0).all()


def test_matched_hedge_survives_a_parallel_move_but_not_a_steepening():
    book = Book(MARKET, seed=0)
    book.position = holding(g30=40_000)
    book.position += hedge_trades(MARKET.cov, book.position, "10Y gilt", MATCH)
    assert book._move(np.full(len(NAMES), 10.0)) == pytest.approx(0)
    steeper = np.where(np.arange(len(NAMES)) == INDEX["30Y gilt"], 5.0, 0.0)
    assert book._move(steeper) == pytest.approx(-5 * 40_000)
    assert book.pnl["curve"] == pytest.approx(-200_000) and book.pnl["level"] == pytest.approx(0)


def test_hedge_choices_rank_as_a_trader_would_expect():
    t = flow.hedge_choices(MARKET, "30Y gilt", 15_000, Params())
    assert t.loc["30Y gilt", "removed"] == pytest.approx(1)
    assert t.loc["10Y gilt", "removed"] > t.loc["5Y gilt", "removed"] > t.loc["2Y gilt", "removed"]
    assert t.loc["Long gilt future", "cost"] < t.loc["30Y gilt", "cost"]


def test_hedging_charges_exactly_the_cost_it_reports():
    book = Book(MARKET, Params(vol_multiplier=1e-9), seed=0)
    book.position = holding(g10=30_000)
    book.cash = float(book.position @ book.level)
    done = book.hedge("Long gilt future")
    assert book.total == pytest.approx(-done["cost"], abs=0.5) and book.net == pytest.approx(0)
    assert book.hedge("Long gilt future") is None


# ── The book ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("seed", range(8))
def test_pnl_always_equals_cash_plus_positions(seed):
    book, rng = Book(MARKET, Params(informed_right=0.6), seed=seed), np.random.default_rng(seed)
    for t in range(150):
        o = random_order(rng)
        if book.within_limits(book.position_after(o, o.size_m)):
            book.show_quote(o, o.size_m, float(book.quote(o, o.size_m).total))
        else:
            book.decline(o)
        if t % 7 == 0:
            book.hedge(rng.choice(HEDGE_WITH), rng.choice([MATCH, BEST]), rng.choice([0.5, 1.0]))
        if t % 50 == 49:
            book.end_day()
        assert sum(book.pnl.values()) == pytest.approx(book.total, abs=1e-3)
    assert book.day == 4


def test_a_fund_that_is_right_costs_you_and_moves_your_other_positions():
    book = Book(MARKET, Params(informed_right=1.0, vol_multiplier=1.0, rivals=1), seed=0)
    out = book.show_quote(order(informed=True), 20, -5.0)       # priced to win
    assert out["won"] and out["informed"] < 0 and book.pnl["informed"] == out["informed"]
    lost = Book(MARKET, Params(informed_right=1.0), seed=0)
    out = lost.show_quote(order(informed=True), 20, 50.0)       # priced to lose
    assert not out["won"] and out["informed"] == 0 and lost.level[INDEX["10Y gilt"]] != MARKET.yields[INDEX["10Y gilt"]] * 100


def test_limits():
    book = Book(MARKET, seed=0)
    book.position = holding(g10=NET_LIMIT - 1000)
    assert not book.within_limits(book.position_after(order(buys=False), 20))
    assert book.within_limits(book.position_after(order(buys=True), 20))
    with pytest.raises(ValueError):
        book.show_quote(order(buys=False), 20, 0.3)


def test_clients_trade_the_right_way_round():
    side = {(client, name): buys for name, buys, _, client, _, _ in CLIENTS}
    assert side["Pension fund", "30Y gilt"] and side["Pension fund", "25Y swap"]     # need duration
    assert not side["Building society", "2Y swap"]                                    # pays fixed against mortgages
    assert side["Corporate treasurer", "5Y swap"]                                     # receives fixed against its bond
    assert order("10Y swap", buys=False).verb == "Pays fixed" and order("10Y swap", buys=False).side == 1


# ── The lab ────────────────────────────────────────────────────────────────

def test_lab_is_repeatable_and_adds_up():
    a, b = (flow_lab.how_to_quote(MARKET, Params(), weeks=30, seed=3) for _ in range(2))
    for m in flow.MODELS:
        assert (a[m]["pnl"] == b[m]["pnl"]).all()
        assert sum(a[m]["buckets"].values()) == pytest.approx(a[m]["mean"])


def test_lab_agrees_with_the_book_you_play():
    """Two separate pieces of code trade the same rules. They should land in the same place."""
    p, played, wins = Params(), [], 0
    for seed in range(400):
        book = Book(MARKET, p, seed=seed)
        for _ in range(64):
            o = random_order(book.rng)
            wins += book.show_quote(o, o.size_m, float(book.quote(o, o.size_m).total))["won"] \
                if book.within_limits(book.position_after(o, o.size_m)) else 0
            if np.abs(hedge_trades(MARKET.cov, book.position, "Long gilt future", BEST)).sum() > 25_000:
                book.hedge("Long gilt future", BEST)
        played.append([book.pnl["spread"], book.pnl["curse"], book.pnl["informed"], book.pnl["hedge"]])
    lab = flow_lab.run(MARKET, p, flow_lab.Rule(25_000), flow_lab.draw(MARKET, p, 200, 0))
    assert wins / (400 * 64) == pytest.approx(lab["win_rate"], abs=0.02)
    spread, curse, informed, _ = np.mean(played, axis=0) * flow_lab.DAYS
    assert spread == pytest.approx(lab["buckets"]["spread"], rel=0.06)
    assert curse == pytest.approx(lab["buckets"]["curse"], rel=0.12)
    assert informed == pytest.approx(lab["buckets"]["informed"], rel=0.12)


def test_waiting_saves_money_and_adds_risk():
    r = flow_lab.when_to_hedge(MARKET, Params(), weeks=300, triggers=[0, 50_000])
    assert r[50_000]["buckets"]["hedge"] > r[0]["buckets"]["hedge"]
    assert r[50_000]["mean"] > r[0]["mean"] and r[50_000]["swing"] > r[0]["swing"]


def test_cheap_hedges_leave_more_risk():
    r = flow_lab.what_to_hedge_with(MARKET, Params(), weeks=300)
    same, future = r["The same bonds and swaps"], r["Long gilt future, least risk"]
    assert same["std"] < future["std"] and same["mean"] < future["mean"]


def test_competition_squeezes_the_margin():
    r = flow_lab.how_many_dealers(MARKET, Params(), weeks=150)
    kept, charged = ([r[n][k] for n in r] for k in ("kept_bp", "charged_bp"))
    assert (np.diff(kept) < 0).all() and (np.diff(charged) < 0).all()
    assert 1 - kept[-1] / charged[-1] > 1 - kept[0] / charged[0]      # the curse takes a bigger share


def test_no_strength_of_desk_lean_controls_curve_risk_like_avellaneda_stoikov():
    draws = flow_lab.draw(MARKET, Params(), 200, 0)
    best = flow_lab.run(MARKET, Params(), flow_lab.Rule(), draws)["std"]
    for strength in (0.4, 1.5, 3.0):
        lean = flow_lab.run(MARKET, Params(model=DESK_LEAN, max_lean_bp=strength), flow_lab.Rule(), draws)["std"]
        assert lean > 1.3 * best


def test_leaning_cuts_risk():
    r = flow_lab.how_to_quote(MARKET, Params(), weeks=300)
    assert r[AVELLANEDA_STOIKOV]["std"] < r[FIXED]["std"]
    assert math.isfinite(r[DESK_LEAN]["mean"])
