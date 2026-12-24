"""Experiments on the rates desk: the same weeks of clients, run under different rules.

Plain Python, no Streamlit. Every run in a comparison sees identical clients, rival
quotes and yield moves, so any difference in the results comes from the rule.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from . import flow
from .flow import (BEST, BUCKETS, CLIENTS, FUTURE, INDEX, MATCH, MODELS, NAMES, NET_LIMIT, OVERNIGHT_SHARE, SAME,
                   SPREAD, TEN, TRADING_MINUTES, Market, Params)

DAYS = 5
MAX_RIVALS = 7


@dataclass(frozen=True)
class Rule:
    """Hedge once the hedge you need reaches `trigger` pounds per bp."""
    trigger: float = 50_000
    instrument: str = "Long gilt future"
    ratio: str = BEST


@dataclass
class Draws:
    """Everything random in a comparison, drawn once and shared by every run."""
    client: np.ndarray
    size: np.ndarray         # multiple of the client's usual size
    right: np.ndarray        # chance draw: is the fund right this time?
    jump: np.ndarray
    error: np.ndarray        # your mid, in standard deviations
    rival_quote: np.ndarray
    rival_error: np.ndarray
    gap: np.ndarray          # share of a trading day until the next client
    shocks: np.ndarray       # yield moves for one full day, correlated
    overnight: np.ndarray


def draw(market: Market, p: Params, weeks: int, seed: int) -> Draws:
    rng = np.random.default_rng(seed)
    orders = max(1, round(TRADING_MINUTES / p.minutes_between_orders))
    shape, n = (DAYS * orders, weeks), len(NAMES)
    root = np.linalg.cholesky(market.cov + 1e-9 * np.eye(n)).T.astype(np.float32) * p.vol_multiplier
    gap = rng.exponential(1.0, (DAYS, orders, weeks))
    return Draws(
        client=rng.integers(len(CLIENTS), size=shape), size=rng.uniform(0.5, 1.5, shape), right=rng.random(shape),
        jump=rng.uniform(0.5, 1.5, shape), error=rng.standard_normal(shape),
        rival_quote=rng.standard_normal((MAX_RIVALS, *shape)), rival_error=rng.standard_normal((MAX_RIVALS, *shape)),
        gap=(gap / gap.sum(1, keepdims=True)).reshape(shape),
        shocks=rng.standard_normal((*shape, n), dtype=np.float32) @ root,
        overnight=rng.standard_normal((DAYS, weeks, n), dtype=np.float32) @ root)


def run(market: Market, p: Params, rule: Rule, draws: Draws) -> dict:
    """Trade every simulated week under one set of rules."""
    steps, weeks = draws.client.shape
    per_day, every, week = steps // DAYS, np.arange(len(NAMES)), np.arange(weeks)
    c_index = np.array([INDEX[c[0]] for c in CLIENTS])
    c_side = np.array([-1.0 if c[1] else 1.0 for c in CLIENTS])
    c_dv01 = np.array([c[2] * market.dv01[INDEX[c[0]]] for c in CLIENTS])
    c_informed = np.array([c[5] for c in CLIENTS])
    follow = market.cov / np.diag(market.cov)[:, None]     # how the curve moves when one point jumps
    book, pnl = np.zeros((weeks, len(NAMES))), {b: np.zeros(weeks) for b in BUCKETS}
    won_count, won_risk, swing = 0, 0.0, np.zeros(weeks)

    def move(change, held):
        level = -held.sum(1) * change[:, TEN]
        pnl["level"] += level
        pnl["curve"] += -(held * change).sum(1) - level

    def trade(trades):
        nonlocal book
        cost = np.abs(trades) * flow.hedge_cost_bp(market, every, trades, p)
        pnl["hedge"] -= cost.sum(1)
        book = book + trades

    for t in range(steps):
        c = draws.client[t]
        i, side, dv01, informed = c_index[c], c_side[c], c_dv01[c] * draws.size[t], c_informed[c]
        q = flow.model_quote(market, i, dv01, side, book, informed, p)
        sd = p.mid_error * SPREAD[i]
        rivals = (q.typical * (1 + p.rival_spread * draws.rival_quote[:p.rivals, t])
                  + sd * draws.rival_error[:p.rivals, t]).min(0) + q.client
        won = q.total + sd * draws.error[t] < rivals
        after = book.copy()
        after[week, i] += side * dv01
        won &= np.abs(after.sum(1)) <= np.maximum(NET_LIMIT, np.abs(book.sum(1)))
        taken = won * dv01
        pnl["spread"] += taken * q.total
        pnl["curse"] += taken * sd * draws.error[t]
        won_count, won_risk = won_count + won.sum(), won_risk + taken.sum()

        # A fund that is right moves the market, whoever it dealt with.
        jump = (informed & (draws.right[t] < p.informed_right)) * p.informed_move_bp * p.vol_multiplier * draws.jump[t]
        move((side * jump)[:, None] * follow[i], book)
        pnl["informed"] -= taken * jump
        book[week, i] += side * taken

        need = flow.hedge_trades(market.cov, book, rule.instrument, rule.ratio)
        act = (np.abs(need).sum(1) > rule.trigger) | (np.abs(book.sum(1)) >= 0.95 * NET_LIMIT)
        trade(need * act[:, None])
        move(draws.shocks[t] * np.sqrt((1 - OVERNIGHT_SHARE) * draws.gap[t])[:, None], book)
        swing += flow.normal_day(market.cov, book, p.vol_multiplier)
        if (t + 1) % per_day == 0:
            move(draws.overnight[t // per_day] * np.sqrt(OVERNIGHT_SHARE), book)
    trade(-book)     # sell everything at the end of the week, at the usual cost

    total = sum(pnl.values())
    return {"pnl": total, "mean": total.mean(), "std": total.std(ddof=1), "bad_week": np.percentile(total, 5),
            "loss_rate": (total < 0).mean(), "swing": (swing / steps).mean(), "win_rate": won_count / (steps * weeks),
            "error": total.std(ddof=1) / np.sqrt(weeks), "won_risk": won_risk / weeks, "buckets": {b: v.mean() for b, v in pnl.items()}}


# ── The experiments ────────────────────────────────────────────────────────

TRIGGERS = [0, 10_000, 25_000, 50_000, 75_000, NET_LIMIT]


def when_to_hedge(market, p, instrument="Long gilt future", ratio=BEST, weeks=500, seed=1, triggers=TRIGGERS) -> dict:
    """Hedge after every trade, wait for a trigger, or wait for the limit."""
    draws = draw(market, p, weeks, seed)
    return {t: run(market, p, Rule(t, instrument, ratio), draws) for t in triggers}


HEDGES = {"The same bonds and swaps": (SAME, MATCH), "Long gilt future, DV01 matched": (NAMES[FUTURE], MATCH),
          "Long gilt future, least risk": (NAMES[FUTURE], BEST), "10Y swap, least risk": ("10Y swap", BEST)}


def what_to_hedge_with(market, p, trigger=25_000, weeks=500, seed=1) -> dict:
    draws = draw(market, p, weeks, seed)
    return {name: run(market, p, Rule(trigger, *how), draws) for name, how in HEDGES.items()}


def how_many_dealers(market, p, rule=Rule(), weeks=500, seed=1) -> dict:
    """More dealers in the auction. What you charge falls, and so does the share of it you keep."""
    draws = draw(market, p, weeks, seed)
    out = {}
    for n in range(1, MAX_RIVALS + 1):
        r = run(market, replace(p, rivals=n), rule, draws)
        charged, curse = r["buckets"]["spread"] / r["won_risk"], r["buckets"]["curse"] / r["won_risk"]
        out[n] = {**r, "charged_bp": charged, "kept_bp": charged + curse}
    return out


def how_to_quote(market, p, rule=Rule(), weeks=500, seed=1) -> dict:
    draws = draw(market, p, weeks, seed)
    return {m: run(market, replace(p, model=m), rule, draws) for m in MODELS}
