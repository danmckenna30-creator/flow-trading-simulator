"""The rates desk: pricing gilt and swap trades, and managing what you are left with.

Plain Python, no Streamlit. The experiments that run this many times are in flow_lab.py.

Units used throughout
---------------------
yield     basis points (bp). 1bp is 0.01%.
quote     bp away from mid, in your favour.
position  DV01 in pounds: what you make if the yield falls 1bp. Long is positive.
P&L       pounds. Position x yield fall.

A client who buys a gilt, or receives fixed on a swap, gains when yields fall. You
take the other side, so you gain when yields rise.

Every pound of P&L comes from one of six places, and they always add up to cash plus
the value of your positions (tests/test_flow.py checks this):

spread    what you charged, measured from where you thought mid was
curse     your mid was wrong, and you win most often when it is wrong in the client's favour
informed  the client knew something and yields moved after the trade
level     the whole curve moved up or down (measured by the 10-year gilt)
curve     maturities or gilts and swaps moved by different amounts. A mismatched hedge leaves this
hedge     the cost of trading in the market
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import pandas as pd

TRADING_MINUTES = 510       # 08:00 to 16:30
OVERNIGHT_SHARE = 0.2       # share of a day's variance that arrives overnight
NET_LIMIT = 100_000         # pounds per bp, summed over every maturity
RISK_LIMIT = 750_000        # pounds, a normal day's P&L swing on the whole book
FUTURE_BASIS_BP = 0.5       # assumed daily wobble of the future against the 10-year gilt
CONTRACT_M = 0.1            # one long gilt future is on 100,000 pounds of gilts

FIXED, DESK_LEAN, AVELLANEDA_STOIKOV = "Fixed margin", "Desk lean", "Avellaneda-Stoikov"
MODELS = [AVELLANEDA_STOIKOV, DESK_LEAN, FIXED]
BUCKETS = ["spread", "curse", "informed", "level", "curve", "hedge"]


@dataclass(frozen=True)
class Instrument:
    name: str
    years: float
    spread_bp: float    # width of the market between dealers
    adv_m: float        # rough daily volume in millions of pounds, sets market impact


# Spreads and volumes are round illustrative numbers. Yields, volatilities and
# correlations are real, from the Bank of England.
INSTRUMENTS = [
    Instrument("2Y gilt", 2, 0.40, 6000), Instrument("5Y gilt", 5, 0.35, 7000),
    Instrument("10Y gilt", 10, 0.30, 9000), Instrument("30Y gilt", 30, 0.40, 4000),
    Instrument("2Y swap", 2, 0.30, 15000), Instrument("5Y swap", 5, 0.30, 10000),
    Instrument("10Y swap", 10, 0.30, 8000), Instrument("25Y swap", 25, 0.40, 3000),
    Instrument("Long gilt future", 10, 0.13, 25000),
]
NAMES = [i.name for i in INSTRUMENTS]
INDEX = {n: k for k, n in enumerate(NAMES)}
TEN, FUTURE = INDEX["10Y gilt"], INDEX["Long gilt future"]
SPREAD = np.array([i.spread_bp for i in INSTRUMENTS])
ADV = np.array([i.adv_m for i in INSTRUMENTS])


# ── The market ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Market:
    yields: np.ndarray      # today's yields, in %
    cov: np.ndarray         # covariance of daily yield moves, in bp squared
    dv01: np.ndarray        # DV01 of one million pounds of each instrument
    date: pd.Timestamp      # the day the yields are from
    days: int               # days of history behind the covariance

    @property
    def vol(self) -> np.ndarray:
        return np.sqrt(np.diag(self.cov))


def dv01_per_million(yield_pct, years):
    """Pounds per bp on one million of a bond priced at 100, paying twice a year."""
    y = np.asarray(yield_pct) / 100
    duration = (1 - (1 + y / 2) ** (-2 * np.asarray(years))) / y
    return duration * 100


def market_from_history(gilts: pd.DataFrame, swaps: pd.DataFrame, days: int = 250) -> Market:
    """Today's curve, and how each point has moved against the others over the last year.

    The long gilt future has no yield history here, so it copies the 10-year gilt plus
    a small independent wobble. That wobble is an assumption.
    """
    both = gilts.add_suffix(" gilt").join(swaps.add_suffix(" swap"), how="inner")[NAMES[:-1]].dropna()
    moves = (both.diff().dropna() * 100).tail(days)
    history = moves.cov().to_numpy()
    n = len(NAMES)
    cov = np.zeros((n, n))
    cov[:-1, :-1] = history
    cov[-1, :-1] = cov[:-1, -1] = history[TEN]
    cov[-1, -1] = history[TEN, TEN] + FUTURE_BASIS_BP ** 2
    yields = np.append(both.iloc[-1].to_numpy(), both.iloc[-1].iloc[TEN])
    return Market(yields, cov, dv01_per_million(yields, [i.years for i in INSTRUMENTS]), both.index[-1], len(moves))


def normal_day(cov: np.ndarray, position: np.ndarray, vol_multiplier: float = 1.0):
    """One standard deviation of a day's P&L on the whole book, allowing for offsets."""
    d = np.asarray(position, float)
    return np.sqrt(np.maximum(np.einsum("...i,ij,...j->...", d, cov, d), 0)) * vol_multiplier


# ── Settings ───────────────────────────────────────────────────────────────

@dataclass
class Params:
    model: str = AVELLANEDA_STOIKOV
    max_lean_bp: float = 0.4         # desk lean when the net DV01 limit is full
    risk_aversion: float = 2.0       # gamma, in millionths per pound
    horizon_min: float = 60.0        # how long you expect to hold a position
    max_view_bp: float = 0.3         # how far a strong view moves your quote
    # Competition
    rivals: int = 3                  # other dealers asked to quote
    rival_spread: float = 0.35       # how much their quotes vary, as a share of a typical quote
    mid_error: float = 0.40          # how wrong each dealer's mid can be, as a share of the market spread
    # Clients
    minutes_between_orders: float = 8.0
    informed_right: float = 0.25     # chance a fund's trade is followed by a move its way
    informed_move_bp: float = 1.0
    # Market
    vol_multiplier: float = 1.0
    impact_factor: float = 0.5
    slippage: float = 0.25           # worst case, as a multiple of the market spread
    hedge_delay_s: float = 10.0      # seconds between deciding to hedge and getting it done


# ── Pricing ────────────────────────────────────────────────────────────────

def impact_bp(market: Market, i, dv01, p: Params):
    """Square-root law: impact = factor x daily vol x sqrt(size / daily volume)."""
    share = np.abs(dv01) / (market.dv01[i] * ADV[i])
    return p.impact_factor * market.vol[i] * p.vol_multiplier * np.sqrt(share)


def typical_quote(market: Market, i, dv01, p: Params):
    """What an average dealer charges: the market spread plus the impact of the size."""
    return SPREAD[i] + impact_bp(market, i, dv01, p)


def hedge_cost_bp(market: Market, i, dv01, p: Params):
    """Average cost of trading in the market: half the spread, slippage and impact."""
    return SPREAD[i] * (0.5 + 0.5 * p.slippage) + impact_bp(market, i, dv01, p)


def fund_charge(p: Params, informed):
    """What a fund's information costs on average. Every dealer adds this for funds."""
    return np.where(informed, p.informed_right * p.informed_move_bp, 0.0)


_X = np.linspace(-9, 9, 7201)
_UPPER = np.array([0.5 * math.erfc(x / math.sqrt(2)) for x in _X])
_E = np.linspace(-4, 4, 81)                     # possible errors in your mid, in standard deviations
_EW = np.exp(-_E ** 2 / 2) / np.exp(-_E ** 2 / 2).sum()


def _win_given_error(quote, typical, error_sd, p: Params):
    """Chance of beating every rival, for each possible error in your own mid."""
    q, w, sd = (np.asarray(x, float)[..., None] for x in (quote, typical, error_sd))
    rival_sd = np.sqrt((p.rival_spread * w) ** 2 + sd ** 2)
    return np.interp((q + sd * _E - w) / rival_sd, _X, _UPPER) ** p.rivals


def win_probability(quote, typical, error_sd, p: Params):
    """Chance your quote is the best one the client sees.

    Each rival quotes the typical price, give or take, from its own estimate of mid.
    """
    return (_win_given_error(quote, typical, error_sd, p) * _EW).sum(-1)


def winners_curse(quote, typical, error_sd, p: Params):
    """How wrong your mid is, on average, on the trades you win. Never positive.

    Dealers who overpay by mistake win more often, so winning is mild bad news.
    """
    win = _win_given_error(quote, typical, error_sd, p) * _EW
    return np.asarray(error_sd) * (win * _E).sum(-1) / np.maximum(win.sum(-1), 1e-12)


@lru_cache(maxsize=64)
def _best_margin(rivals: int, rival_spread: float):
    """The quote that earns most on average with no position, as a share of the typical quote.

    Returns a grid of (mid error / typical quote), the margin you keep, and the extra you
    need to charge for the winner's curse.
    """
    p = Params(rivals=rivals, rival_spread=rival_spread)
    ratio, quotes = np.linspace(0, 2, 41), np.linspace(0.01, 3, 600)
    kept, extra = [], []
    for r in ratio:
        one, error = np.ones_like(quotes), np.full_like(quotes, r)
        curse = winners_curse(quotes, one, error, p)
        best = np.argmax(win_probability(quotes, one, error, p) * (quotes + curse))
        kept.append(quotes[best] + curse[best])
        extra.append(-curse[best])
    return ratio, np.array(kept), np.array(extra)


def as_quotes(position, size, gamma, k, variance):
    """Avellaneda-Stoikov distances from mid as (bid, ask).

    position  signed inventory q
    size      order size n (the paper uses 1)
    gamma     risk aversion
    k         how fast you lose the trade as you widen
    variance  sigma^2 x (T - t), price variance over the remaining horizon

    The reservation price sits q x gamma x variance below mid when you are long.
    For n = 1 the bid and ask add up to the paper's result:
        gamma x variance + (2 / gamma) x ln(1 + gamma / k)
    """
    gamma = max(gamma, 1e-15)
    margin = np.log1p(gamma * size / k) / (gamma * size)
    risk = gamma * variance
    return margin + risk * (size / 2 + position), margin + risk * (size / 2 - position)


@dataclass
class Quote:
    typical: float    # an average dealer's quote for this trade
    margin: float     # what the model charges with nothing else going on
    curse: float      # added because winning suggests your mid is wrong
    client: float     # added because funds are sometimes right
    lean: float       # added, or taken off, because of what you hold
    view: float       # added, or taken off, because of your view
    total: float


def model_quote(market: Market, i, dv01, side, position, informed, p: Params, view: float = 0.0,
                model: str | None = None) -> Quote:
    """The model's price for one client trade. Works on numbers or on numpy arrays.

    side is +1 when you would be buying and -1 when you would be selling.

    Avellaneda-Stoikov leans against the risk of the whole book, not one bond. If you are
    long 30-year gilts, buying 10-years adds to the same risk, so you pay less for them too.
    """
    model = model or p.model
    i, position = np.asarray(i), np.asarray(position, float)
    typical = typical_quote(market, i, dv01, p)
    ratio, kept, extra = _best_margin(p.rivals, p.rival_spread)
    error = p.mid_error * SPREAD[i] / typical
    margin, curse = typical * np.interp(error, ratio, kept), typical * np.interp(error, ratio, extra)

    lean = np.zeros_like(margin)
    if model == DESK_LEAN:
        lean = side * np.clip(position.sum(-1) / NET_LIMIT, -1, 1) * p.max_lean_bp
    elif model == AVELLANEDA_STOIKOV:
        gamma = p.risk_aversion * 1e-6
        cov = market.cov[i] * p.vol_multiplier ** 2
        variance = np.take_along_axis(cov, i[..., None], -1)[..., 0]
        held = (cov * position).sum(-1) / variance     # the book, restated in this instrument
        time = p.horizon_min / TRADING_MINUTES * (1 - OVERNIGHT_SHARE)
        bid, ask = as_quotes(held, dv01, gamma, 1 / margin, variance * time)
        lean = np.where(np.asarray(side) > 0, bid, ask) - margin
    client, tilt = fund_charge(p, informed), -side * view * p.max_view_bp
    return Quote(typical, margin, curse, client, lean, tilt, np.maximum(margin + curse + client + lean + tilt, 0.0))


# ── Hedging ────────────────────────────────────────────────────────────────

SAME = "The same bonds and swaps"
HEDGE_WITH = ["Long gilt future", SAME, "10Y gilt", "30Y gilt", "10Y swap"]
MATCH, BEST = "Match the DV01", "Least risk left over"


def hedge_trades(cov: np.ndarray, position: np.ndarray, instrument: str, ratio: str = MATCH) -> np.ndarray:
    """The trades that hedge a book, as DV01 in each instrument.

    Match the DV01: sell as many pounds per bp as you own.
    Least risk left over: size it by how the two have actually moved together,
    which is covariance / variance, the slope of a regression line.
    """
    position = np.asarray(position, float)
    if instrument == SAME:
        return -position
    j, trades = INDEX[instrument], np.zeros_like(position)
    trades[..., j] = -position.sum(-1) if ratio == MATCH else -(position @ cov[j]) / cov[j, j]
    return trades


def hedge_choices(market: Market, name: str, dv01: float, p: Params) -> pd.DataFrame:
    """Every way to hedge one position: how much to trade, what it costs, what risk is left."""
    position = np.zeros(len(NAMES))
    position[INDEX[name]] = dv01
    before = normal_day(market.cov, position, p.vol_multiplier)
    rows = []
    for hedge in [name] + [n for n in NAMES if n != name]:
        trade = hedge_trades(market.cov, position, hedge, BEST)
        j = INDEX[hedge]
        after = normal_day(market.cov, position + trade, p.vol_multiplier)
        cost = abs(trade[j]) * hedge_cost_bp(market, j, trade[j], p)
        rows.append({"hedge": hedge, "ratio": abs(trade[j] / dv01), "millions": abs(trade[j]) / market.dv01[j],
                     "cost": float(cost), "left": float(after), "removed": 1 - float(after / before)})
    return pd.DataFrame(rows).set_index("hedge")


# ── Client orders ──────────────────────────────────────────────────────────

@dataclass
class Order:
    instrument: str
    client_buys: bool      # buys the gilt, or receives fixed on the swap
    size_m: float
    client: str
    reason: str
    informed: bool         # a fund that is sometimes right about the next move

    @property
    def index(self) -> int:
        return INDEX[self.instrument]

    @property
    def side(self) -> int:
        """+1 if you end up buying."""
        return -1 if self.client_buys else 1

    @property
    def verb(self) -> str:
        if self.instrument.endswith("swap"):
            return "Receives fixed" if self.client_buys else "Pays fixed"
        return "Buys" if self.client_buys else "Sells"

    def describe(self, size_m: float | None = None) -> str:
        swap = self.instrument.endswith("swap")
        return f"{self.verb} {'on a ' if swap else ''}£{size_m or self.size_m:.0f}m {'' if swap else 'of the '}{self.instrument}"


# (instrument, client buys?, typical size in millions, client, reason, informed)
CLIENTS = [
    ("2Y gilt", True, 40, "Bank treasury", "Topping up its liquidity buffer", False),
    ("2Y gilt", False, 50, "Macro fund", "Thinks Bank Rate stays higher for longer", True),
    ("5Y gilt", True, 25, "Overseas central bank", "Adding to sterling reserves", False),
    ("5Y gilt", False, 25, "Asset manager", "Raising cash to meet withdrawals", False),
    ("10Y gilt", True, 20, "Asset manager", "Buying duration after the sell-off", False),
    ("10Y gilt", False, 20, "Insurer", "Switching gilts into corporate bonds", False),
    ("10Y gilt", False, 25, "Macro fund", "Cutting duration before UK CPI", True),
    ("10Y gilt", True, 20, "Hedge fund", "Thinks the market is pricing too many hikes", True),
    ("30Y gilt", True, 10, "Pension fund", "Matching long-dated pension payments", False),
    ("30Y gilt", False, 8, "Life insurer", "Selling after a block of annuity claims", False),
    ("30Y gilt", False, 8, "Hedge fund", "Steepener, selling the long end", True),
    ("2Y swap", False, 40, "Building society", "Hedging new fixed-rate mortgages", False),
    ("2Y swap", True, 50, "Macro fund", "Betting on Bank Rate cuts", True),
    ("5Y swap", False, 20, "Building society", "Hedging five-year fixed mortgages", False),
    ("5Y swap", True, 25, "Corporate treasurer", "Swapping a new fixed bond issue into floating", False),
    ("10Y swap", False, 15, "Utility company", "Fixing the cost of floating-rate debt", False),
    ("10Y swap", True, 15, "Relative-value fund", "Thinks swaps are cheap against gilts", True),
    ("25Y swap", True, 8, "Pension fund", "Adding duration without using cash", False),
    ("25Y swap", False, 8, "Infrastructure borrower", "Fixing the rate on a long project loan", False),
]


def random_order(rng: np.random.Generator, instruments: list[str] | None = None) -> Order:
    pool = [c for c in CLIENTS if not instruments or c[0] in instruments] or CLIENTS
    name, buys, typical, client, reason, informed = pool[rng.integers(len(pool))]
    step = 5 if typical >= 20 else 1
    size = max(step, round(typical * rng.uniform(0.5, 1.5) / step) * step)
    return Order(name, buys, float(size), client, reason, informed)


# ── The book ───────────────────────────────────────────────────────────────

@dataclass
class Book:
    """One trading session, starting from today's real curve."""
    market: Market
    params: Params = field(default_factory=Params)
    seed: int | None = None

    def __post_init__(self):
        n = len(NAMES)
        self.rng = np.random.default_rng(self.seed)
        self.level = self.market.yields * 100          # yields in bp
        self.position = np.zeros(n)                    # DV01 by instrument
        self.cash = 0.0
        self.pnl = {b: 0.0 for b in BUCKETS}
        self.minutes, self.day, self.traded = 0.0, 1, 0.0
        self.log, self.history = [], [0.0]
        self.root = np.linalg.cholesky(self.market.cov + 1e-9 * np.eye(n))

    @property
    def net(self) -> float:
        return float(self.position.sum())

    @property
    def total(self) -> float:
        """Cash plus the value of what you hold. A long position loses as yields rise."""
        return float(self.cash - self.position @ self.level)

    def swing(self, position=None) -> float:
        """A normal day's P&L swing on the book, or on one you are considering."""
        held = self.position if position is None else position
        return float(normal_day(self.market.cov, held, self.params.vol_multiplier))

    def scenarios(self) -> tuple[float, float]:
        """P&L if every yield rises 10bp, and if 30-years rise 10bp more than 2-years."""
        tilt = np.interp([i.years for i in INSTRUMENTS], [2, 10, 30], [-5, 0, 5])
        return float(-self.position.sum() * 10), float(-self.position @ tilt)

    # Yield moves
    def _move(self, change: np.ndarray, skip: float = 0.0, skip_index: int = 0) -> float:
        """Move the curve. `skip` is a new trade whose P&L is counted elsewhere."""
        held = self.position.copy()
        held[skip_index] -= skip
        total, level = -held @ change, -held.sum() * change[TEN]
        self.pnl["level"] += level
        self.pnl["curve"] += total - level
        self.level = self.level + change
        return total

    def _random_move(self, share_of_day: float) -> float:
        z = self.rng.standard_normal(len(NAMES))
        return self._move(self.root @ z * self.params.vol_multiplier * math.sqrt(share_of_day))

    def _pass_time(self):
        """Yields drift until the next client asks."""
        dt = float(self.rng.exponential(self.params.minutes_between_orders))
        self.minutes += dt
        self._random_move((1 - OVERNIGHT_SHARE) * dt / TRADING_MINUTES)
        self.history.append(self.total)

    # What you can do
    def dv01(self, order: Order, size_m: float) -> float:
        return size_m * float(self.market.dv01[order.index])

    def error_sd(self, i: int) -> float:
        return self.params.mid_error * float(SPREAD[i])

    def quote(self, order: Order, size_m: float, view: float = 0.0, side: int | None = None) -> Quote:
        return model_quote(self.market, order.index, self.dv01(order, size_m), side or order.side, self.position,
                           order.informed, self.params, view)

    def position_after(self, order: Order, size_m: float) -> np.ndarray:
        after = self.position.copy()
        after[order.index] += order.side * self.dv01(order, size_m)
        return after

    def within_limits(self, after: np.ndarray) -> bool:
        """Inside both limits, or at least moving back towards them."""
        net_ok = abs(after.sum()) <= max(NET_LIMIT, abs(self.net))
        return bool(net_ok and self.swing(after) <= max(RISK_LIMIT, self.swing()))

    def show_quote(self, order: Order, size_m: float, quote: float) -> dict:
        """Send your price. The client deals with whoever is best."""
        if not self.within_limits(self.position_after(order, size_m)):
            raise ValueError("That trade would take you past your risk limits.")
        p, i, dv01 = self.params, order.index, self.dv01(order, size_m)
        charge = float(fund_charge(p, order.informed))
        typical, sd = float(typical_quote(self.market, i, dv01, p)), self.error_sd(i)
        error = float(self.rng.normal(0, sd))          # your mid against the true one
        rivals = typical * (1 + p.rival_spread * self.rng.standard_normal(p.rivals)) + charge \
            + self.rng.normal(0, sd, p.rivals)
        best_rival, kept = float(rivals.min()), quote + error
        won = kept < best_rival
        out = {"won": won, "rank": int((rivals < kept).sum()) + 1, "gap": abs(best_rival - kept),
               "spread": 0.0, "curse": 0.0, "informed": 0.0}
        if won:
            self.position[i] += order.side * dv01
            self.cash += order.side * dv01 * (self.level[i] + order.side * kept)
            out["spread"], out["curse"] = dv01 * quote, dv01 * error
            self.pnl["spread"] += out["spread"]
            self.pnl["curse"] += out["curse"]
            self.traded += dv01

        # A fund that is right moves the market, whoever it dealt with.
        if order.informed and self.rng.random() < p.informed_right:
            jump = p.informed_move_bp * p.vol_multiplier * self.rng.uniform(0.5, 1.5)
            change = order.side * jump * self.market.cov[i] / self.market.cov[i, i]
            self._move(change, skip=order.side * dv01 if won else 0.0, skip_index=i)
            out["informed"] = -dv01 * jump if won else 0.0
            self.pnl["informed"] += out["informed"]
        self._record("Won" if won else "Lost", order, size_m, quote, out)
        self._pass_time()
        return out

    def decline(self, order: Order):
        self._record("Passed", order, order.size_m, None, {})
        self._pass_time()

    def plan_hedge(self, instrument: str, ratio: str = MATCH, fraction: float = 1.0) -> dict:
        """What a hedge would trade, cost and leave you with. Nothing happens yet."""
        trades = hedge_trades(self.market.cov, self.position, instrument, ratio) * fraction
        trades[np.abs(trades) < 1] = 0.0
        cost = np.abs(trades) * hedge_cost_bp(self.market, np.arange(len(NAMES)), trades, self.params)
        after = self.position + trades
        return {"trades": trades, "cost": float(cost.sum()), "after": after, "swing": self.swing(after)}

    def hedge(self, instrument: str, ratio: str = MATCH, fraction: float = 1.0) -> dict | None:
        p, plan = self.params, self.plan_hedge(instrument, ratio, fraction)
        trades = plan["trades"]
        if not trades.any():
            return None
        # The market can move either way while you get the hedge done.
        delay = self.rng.uniform(0, p.hedge_delay_s) / 60 / TRADING_MINUTES
        self._random_move((1 - OVERNIGHT_SHARE) * delay)
        slip = self.rng.uniform(0, p.slippage, len(NAMES)) * SPREAD
        cost_bp = 0.5 * SPREAD + slip + impact_bp(self.market, np.arange(len(NAMES)), trades, p)
        cost = float((np.abs(trades) * cost_bp).sum())
        self.cash += float(trades @ self.level) - cost
        self.position = self.position + trades
        self.pnl["hedge"] -= cost
        self.history.append(self.total)
        return {"cost": cost, "trades": trades}

    def end_day(self) -> float:
        """Go home with what you have, and take whatever happens overnight."""
        change = self._random_move(OVERNIGHT_SHARE)
        self.day, self.minutes = self.day + 1, 0.0
        self.history.append(self.total)
        return change

    def _record(self, result, order, size_m, quote, out):
        self.log.append({
            "day": self.day, "minute": round(self.minutes), "result": result, "client": order.client,
            "trade": f"{order.verb} {order.instrument}", "size_m": size_m,
            "quote_bp": None if quote is None else round(quote, 2),
            "rank": out.get("rank"), "gap_bp": None if not out else round(out["gap"], 2),
            "charged": round(out.get("spread", 0)), "mid_error": round(out.get("curse", 0)),
            "moved_after": round(out.get("informed", 0))})
