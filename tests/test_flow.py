import numpy as np
import pytest

from terminal import flow
from terminal.flow import (ASSETS, AVELLANEDA_STOIKOV, CLIENTS, DESK_SKEW, NO_SKEW, Book, Order, Params, as_quotes,
                           compare_models, expected_hedge_cost, model_quote, random_order, reference_quote,
                           win_probability)

SPY = ASSETS["S&P 500 (SPY)"]


def order(buys=True, size=2.0, informed=False, asset="S&P 500 (SPY)"):
    return Order(asset, buys, size, "Test", "Test", informed)


def test_avellaneda_stoikov_matches_the_paper():
    # Section 3.3 of the 2008 paper: gamma=0.1, sigma=2, k=1.5, T=1.
    # Its reported average spread is 1.49, the mean of the formula over time.
    spreads = [sum(as_quotes(0, 1, 0.1, 1.5, 4 * (1 - t))) for t in np.linspace(0, 1, 201)]
    assert np.mean(spreads) == pytest.approx(1.49, abs=0.005)
    # Being long lowers both prices: worse bid for sellers, better ask for buyers.
    bid, ask = as_quotes(5, 1, 0.1, 1.5, 4)
    assert (bid - ask) / 2 == pytest.approx(5 * 0.1 * 4)


def test_reference_quote_is_the_best_quote_when_flat():
    p, ref = Params(), reference_quote(SPY, 2, Params())
    quotes = np.linspace(0.01, 5 * ref, 5000)
    best = quotes[np.argmax(quotes * win_probability(quotes, ref, p))]
    assert best == pytest.approx(ref, rel=0.01)


@pytest.mark.parametrize("model", [DESK_SKEW, AVELLANEDA_STOIKOV])
def test_long_positions_charge_sellers_more_and_buyers_less(model):
    p = Params(model=model)
    flat_sell, long_sell = (model_quote(SPY, False, 1, q, p).quote_bps for q in (0, 5))
    flat_buy, long_buy = (model_quote(SPY, True, 1, q, p).quote_bps for q in (0, 5))
    assert long_sell > flat_sell and long_buy < flat_buy


def test_bullish_view_pays_up_to_get_long():
    p = Params(view_weight=1.0)
    assert model_quote(SPY, False, 1, 0, p, view=1).quote_bps < model_quote(SPY, False, 1, 0, p, view=0).quote_bps
    assert model_quote(SPY, True, 1, 0, p, view=1).quote_bps > model_quote(SPY, True, 1, 0, p, view=0).quote_bps


def test_every_client_order_can_be_hedged_at_a_profit():
    # In v1 all 16 orders lost money when hedged, so the game could not be won.
    for name, _, size, *_ in CLIENTS:
        assert reference_quote(ASSETS[name], size, Params()) > expected_hedge_cost(ASSETS[name], size, Params()), name


@pytest.mark.parametrize("seed", range(10))
def test_pnl_buckets_always_add_up_to_cash_plus_positions(seed):
    book = Book(Params(toxic_flow_prob=0.5), seed=seed)
    rng = np.random.default_rng(seed)
    for i in range(200):
        o = random_order(rng)
        if book.within_limit(o, o.size_m):
            book.show_quote(o, o.size_m, float(book.quote(o, o.size_m).quote_bps))
        else:
            book.decline(o)
        if i % 9 == 0 and book.positions():
            book.hedge(next(iter(book.positions())), rng.choice([0.5, 1.0]))
        if i % 50 == 49:
            book.end_day()
        assert sum(book.pnl.values()) == pytest.approx(book.total, abs=1e-4)


def test_informed_clients_cost_money():
    # In v1 the informed flag never reached the engine, so this was always zero.
    book = Book(Params(toxic_flow_prob=1.0), seed=0)
    result = book.show_quote(order(informed=True), 2.0, 0.0)
    assert result["dealt"] and result["adverse"] < 0 and book.pnl["adverse"] == result["adverse"]
    assert book.mids["S&P 500 (SPY)"] > 1.0  # they bought, the price rose


def test_hedging_charges_the_full_cost_it_reports():
    book = Book(Params(vol_multiplier=1e-9), seed=0)
    book.show_quote(order(), 2.0, 0.0)
    before = book.total
    h = book.hedge("S&P 500 (SPY)")
    assert book.total - before == pytest.approx(-h["cost"], abs=0.01)
    assert book.position_m("S&P 500 (SPY)") == pytest.approx(0)


def test_latency_is_risk_not_a_guaranteed_cost():
    moves = []
    for seed in range(3000):
        book = Book(Params(), seed=seed)
        book.units["S&P 500 (SPY)"] = 5e6
        book.hedge("S&P 500 (SPY)")
        moves.append(book.pnl["inventory"])
    assert abs(np.mean(moves)) < 3 * np.std(moves) / np.sqrt(len(moves))


def play(seed, careful, orders=60):
    """Quote the model's price and hedge past the trigger. The careful trader also
    charges hedge funds and macro funds double."""
    book = Book(Params(), seed=seed)
    for _ in range(orders):
        o = random_order(book.rng)
        if book.within_limit(o, o.size_m):
            wary = careful and any(w in o.client for w in ("fund", "CTA")) and "Pension" not in o.client
            book.show_quote(o, o.size_m, float(book.quote(o, o.size_m).quote_bps) * (2 if wary else 1))
        for name, size in book.positions().items():
            if abs(size) >= flow.HEDGE_TRIGGER:
                book.hedge(name)
    return book.total


def test_judging_the_client_pays():
    careful, naive = (np.mean([play(s, c) for s in range(600)]) for c in (True, False))
    assert careful > 0 and careful > naive


def test_position_limit():
    book = Book(seed=0)
    book.units["S&P 500 (SPY)"] = 19.5e6
    assert not book.within_limit(order(buys=False), 2.0)
    assert book.within_limit(order(buys=True), 2.0)
    with pytest.raises(ValueError):
        book.show_quote(order(buys=False), 2.0, 1.0)


def test_skewing_cuts_risk():
    r = compare_models("S&P 500 (SPY)", Params(), sessions=400)
    for model in (DESK_SKEW, AVELLANEDA_STOIKOV):
        assert r[model]["std"] < r[NO_SKEW]["std"]
        assert r[model]["avg_position"] < r[NO_SKEW]["avg_position"]


def test_same_seed_same_result():
    a, b = (compare_models("EUR/USD", Params(), sessions=50, seed=3) for _ in range(2))
    assert all((a[m]["pnl"] == b[m]["pnl"]).all() for m in flow.MODELS)


def test_hedgers_trade_the_right_way_round():
    side = {client: buys for _, buys, _, client, _, _ in CLIENTS}
    assert side["Airline"] and side["Utility"]                          # buy what they will use
    assert not side["Oil producer"] and not side["Gas producer"]        # sell what they will produce
