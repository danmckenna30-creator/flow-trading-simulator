"""Market-making engine for the flow simulator. Plain Python, no Streamlit.

Units used throughout
---------------------
quote    bps from mid, charged to the client. 10 bps on $1m earns $1,000.
size     USD millions ("lots" in the Avellaneda-Stoikov formulas).
vol      bps per trading day.
P&L      USD. $1m x 1bp = $100.

Every dollar of P&L comes from one of five places, and they always add up to
cash + position value (tests/test_flow.py checks this):

spread      what the client paid relative to mid
adverse     the client knew something and the price jumped after the trade
inventory   ordinary price moves on what you are holding
hedge       the cost of trading out in the market
overnight   the gap between today's close and tomorrow's open
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

TRADING_MINUTES = 390
USD_PER_BP_LOT = 100.0  # $1m moved by 1bp
MAX_POSITION = 20.0     # $m per instrument
HEDGE_TRIGGER = 2.0     # $m, where the screen starts to nag

NO_SKEW = "No skew"
DESK_SKEW = "Desk skew"
AVELLANEDA_STOIKOV = "Avellaneda-Stoikov"
MODELS = [DESK_SKEW, AVELLANEDA_STOIKOV, NO_SKEW]


@dataclass(frozen=True)
class Asset:
    name: str
    ticker: str
    category: str
    region: str
    spread_bps: float   # width of the inter-dealer market
    adv_usd: float      # rough daily volume, sets market impact
    daily_vol_bps: float


# Spreads, volumes and vols are round illustrative numbers, not live quotes.
ASSETS = {a.name: a for a in [
    Asset("S&P 500 (SPY)",      "SPY",      "Equities",    "US",     0.5, 30e9,   120),
    Asset("NASDAQ (QQQ)",       "QQQ",      "Equities",    "US",     0.5, 15e9,   160),
    Asset("FTSE 100 (ISF)",     "ISF.L",    "Equities",    "Europe", 1.0, 0.5e9,  110),
    Asset("EUR/USD",            "EURUSD=X", "FX",          "Europe", 0.3, 1000e9, 60),
    Asset("GBP/USD",            "GBPUSD=X", "FX",          "Europe", 0.5, 350e9,  80),
    Asset("USD/JPY",            "JPY=X",    "FX",          "Asia",   0.3, 700e9,  70),
    Asset("USD/CHF",            "CHF=X",    "FX",          "Europe", 0.5, 180e9,  70),
    Asset("US 2Y (SHY)",        "SHY",      "Rates",       "US",     0.3, 1e9,    30),
    Asset("US 10Y (IEF)",       "IEF",      "Rates",       "US",     0.5, 2e9,    70),
    Asset("US 30Y (TLT)",       "TLT",      "Rates",       "US",     0.8, 2.5e9,  120),
    Asset("Brent crude (BZ=F)", "BZ=F",     "Commodities", "Global", 2.0, 3e9,    200),
    Asset("Gold (GC=F)",        "GC=F",     "Commodities", "Global", 1.0, 5e9,    100),
    Asset("Copper (HG=F)",      "HG=F",     "Commodities", "Global", 2.0, 1e9,    180),
    Asset("Natural gas (NG=F)", "NG=F",     "Commodities", "US",     3.0, 1e9,    350),
]}


@dataclass
class Params:
    model: str = DESK_SKEW
    # Desk skew
    max_lean_bps: float = 5.0        # lean when the position limit is full
    # Avellaneda-Stoikov
    risk_aversion: float = 2.0       # gamma, in units of 1e-4 per (bp x $m)
    horizon_min: float = 60.0        # how long you expect to hold a position
    # Your own view
    max_view_skew_bps: float = 5.0
    view_weight: float = 0.0         # 0 = inventory only, 1 = view only
    # Clients
    quote_sensitivity: float = 1.0   # k, relative to the reference quote
    minutes_between_orders: float = 3.0
    toxic_flow_prob: float = 0.20    # chance an informed client is right
    toxic_jump_bps: float = 8.0      # in a market with 1% daily vol, scaled for others
    # Market
    vol_multiplier: float = 1.0
    overnight_vol_scale: float = 0.6
    slippage_min: float = 0.0        # multiples of the market spread
    slippage_max: float = 1.0
    latency_ms_max: float = 1000.0
    impact_factor: float = 0.5


# ── Pricing ────────────────────────────────────────────────────────────────

def vol_bps(asset: Asset, p: Params, minutes: float = TRADING_MINUTES):
    """Volatility over a number of minutes, in bps. Scales with root time."""
    return asset.daily_vol_bps * p.vol_multiplier * np.sqrt(np.asarray(minutes) / TRADING_MINUTES)


def jump_bps(asset: Asset, p: Params):
    """How far an informed client moves the price. Bigger in more volatile markets."""
    return p.toxic_jump_bps * asset.daily_vol_bps * p.vol_multiplier / 100


def impact_bps(asset: Asset, size_m, p: Params):
    """Square-root law: impact = factor x daily vol x sqrt(size / daily volume)."""
    share = np.abs(size_m) * 1e6 / asset.adv_usd
    return p.impact_factor * asset.daily_vol_bps * p.vol_multiplier * np.sqrt(share)


def reference_quote(asset: Asset, size_m, p: Params):
    """A typical dealer's quote for this size, in bps from mid.

    Width: the market spread, or a quarter of one-minute vol if that is larger,
    which covers roughly 15 seconds of price risk. Plus the impact of the size.
    """
    width = max(asset.spread_bps, 0.25 * float(vol_bps(asset, p, 1)))
    return width + impact_bps(asset, size_m, p)


def expected_hedge_cost(asset: Asset, size_m, p: Params):
    """Average cost of trading out, in bps: half-spread + slippage + impact."""
    slippage = 0.5 * (p.slippage_min + p.slippage_max) * asset.spread_bps
    return 0.5 * asset.spread_bps + slippage + impact_bps(asset, size_m, p)


def win_probability(quote_bps, reference_bps, p: Params):
    """Chance the client deals: exp(-k x quote), with k = sensitivity / reference.

    This is the arrival model in Avellaneda and Stoikov (2008). Expected revenue
    is quote x exp(-k x quote), which peaks at quote = 1/k. So with sensitivity
    1, the reference quote is the best one for a dealer with no position.
    """
    k = p.quote_sensitivity / reference_bps
    return np.exp(-k * np.maximum(quote_bps, 0.0))


def as_quotes(position, size, gamma, k, variance):
    """Avellaneda-Stoikov distances from mid as (bid, ask).

    position  signed inventory q
    size      order size n (the paper uses 1)
    gamma     risk aversion
    k         how fast clients walk away as the quote widens
    variance  sigma^2 x (T - t), price variance over the remaining horizon

    The reservation price sits q x gamma x variance below mid when you are long.
    For n = 1 the bid and ask add up to the paper's result:
        gamma x variance + (2 / gamma) x ln(1 + gamma / k)
    """
    gamma = max(gamma, 1e-9)
    margin = np.log1p(gamma * size / k) / (gamma * size)
    risk = gamma * variance
    return margin + risk * (size / 2 + position), margin + risk * (size / 2 - position)


@dataclass
class Quote:
    reference_bps: float
    base_bps: float
    inventory_bps: float   # added because of what you hold
    view_bps: float        # added because of your view
    quote_bps: float       # the model's price, never below mid


def model_quote(asset: Asset, client_buys, size_m, position_m, p: Params, view: float = 0.0,
                model: str | None = None) -> Quote:
    """The model's price for one client order. Works on numbers or numpy arrays.

    Long and the client sells to you: you charge more, it adds to your risk.
    Long and the client buys from you: you charge less, it gets you out.
    """
    model = model or p.model
    ref = reference_quote(asset, size_m, p)
    adds = np.where(client_buys, -1.0, 1.0)  # +1 when you would be buying

    if model == AVELLANEDA_STOIKOV:
        gamma = p.risk_aversion * 1e-4
        variance = float(vol_bps(asset, p, p.horizon_min)) ** 2
        flat, _ = as_quotes(0.0, size_m, gamma, p.quote_sensitivity / ref, variance)
        bid, ask = as_quotes(position_m, size_m, gamma, p.quote_sensitivity / ref, variance)
        base, inventory = flat, np.where(client_buys, ask, bid) - flat
    elif model == DESK_SKEW:
        fill = np.clip(np.asarray(position_m) / MAX_POSITION, -1, 1)
        base, inventory = ref, fill * p.max_lean_bps * adds
    else:
        base, inventory = ref, np.zeros_like(ref * adds)

    view_shift = -view * p.max_view_skew_bps * adds
    w = p.view_weight
    inventory, view_shift = (1 - w) * inventory, w * view_shift
    return Quote(ref, base, inventory, view_shift, np.maximum(base + inventory + view_shift, 0.0))


# ── Client orders ──────────────────────────────────────────────────────────

@dataclass
class Order:
    asset: str
    client_buys: bool
    size_m: float
    client: str
    reason: str
    informed: bool   # hidden from the trader until after the deal


# (asset, client buys?, typical $m, client, reason, informed)
CLIENTS = [
    ("S&P 500 (SPY)", True, 2, "Pension fund", "Quarter-end rebalance back into equities", False),
    ("S&P 500 (SPY)", False, 5, "Hedge fund", "Cutting equity risk quickly", True),
    ("NASDAQ (QQQ)", True, 1.5, "Asset manager", "Adding tech exposure for a new mandate", False),
    ("NASDAQ (QQQ)", False, 3, "Hedge fund", "Reducing a concentrated tech position", True),
    ("FTSE 100 (ISF)", True, 1, "Wealth manager", "Model portfolio top-up", False),
    ("FTSE 100 (ISF)", False, 1.5, "Hedge fund", "Selling UK equities ahead of data", True),
    ("EUR/USD", True, 3, "European exporter", "Converting dollar receipts into euros", False),
    ("EUR/USD", False, 2.5, "Macro fund", "Short euro on a dovish ECB view", True),
    ("GBP/USD", True, 1.5, "UK insurer", "Bringing overseas income back to sterling", False),
    ("GBP/USD", False, 2, "Macro fund", "Selling sterling before the BoE", True),
    ("USD/JPY", False, 2, "Macro fund", "Buying yen as a safe haven", True),
    ("USD/JPY", True, 2, "Japanese importer", "Buying dollars to pay suppliers", False),
    ("USD/CHF", True, 1.5, "Swiss corporate", "Buying dollars for a US acquisition", False),
    ("USD/CHF", False, 1, "Private bank", "Client switching dollars into francs", False),
    ("US 2Y (SHY)", True, 3, "Corporate treasurer", "Parking cash at the short end", False),
    ("US 2Y (SHY)", False, 4, "Macro fund", "Positioning for higher policy rates", True),
    ("US 10Y (IEF)", True, 4, "Asset manager", "Extending duration", False),
    ("US 10Y (IEF)", False, 2, "Hedge fund", "Cutting duration before CPI", True),
    ("US 30Y (TLT)", True, 5, "Pension fund", "Matching long-dated liabilities", False),
    ("US 30Y (TLT)", False, 3, "Hedge fund", "Steepener, selling the long end", True),
    ("Brent crude (BZ=F)", True, 1, "Airline", "Locking in next year's fuel cost", False),
    ("Brent crude (BZ=F)", False, 1, "Oil producer", "Hedging future production", False),
    ("Brent crude (BZ=F)", True, 1.5, "Commodity fund", "Buying on a supply headline", True),
    ("Gold (GC=F)", True, 1, "Private bank", "Clients adding a safe haven", False),
    ("Gold (GC=F)", False, 1, "Asset manager", "Rotating out of gold into equities", False),
    ("Copper (HG=F)", True, 0.75, "Cable manufacturer", "Locking in raw material cost", False),
    ("Copper (HG=F)", False, 1, "CTA", "Trend signal turned negative", True),
    ("Natural gas (NG=F)", True, 0.75, "Utility", "Covering winter demand", False),
    ("Natural gas (NG=F)", False, 1, "Gas producer", "Hedging next season's output", False),
]


def random_order(rng: np.random.Generator, category: str = "All", region: str = "Global") -> Order:
    pool = [c for c in CLIENTS
            if category in ("All", ASSETS[c[0]].category)
            and region in ("Global", ASSETS[c[0]].region)]
    pool = pool or [c for c in CLIENTS if category in ("All", ASSETS[c[0]].category)] or CLIENTS
    name, buys, typical, client, reason, informed = pool[rng.integers(len(pool))]
    size = max(0.25, round(typical * rng.uniform(0.5, 1.5) * 4) / 4)
    return Order(name, buys, size, client, reason, informed)


# ── The book ───────────────────────────────────────────────────────────────

BUCKETS = ["spread", "adverse", "inventory", "hedge", "overnight"]


@dataclass
class Book:
    """One trading session. Prices are indexed to 1.0 at the start."""
    params: Params = field(default_factory=Params)
    seed: int | None = None
    units: dict = field(default_factory=dict)
    mids: dict = field(default_factory=lambda: {a: 1.0 for a in ASSETS})
    cash: float = 0.0
    pnl: dict = field(default_factory=lambda: {b: 0.0 for b in BUCKETS})
    minutes: float = 0.0
    day: int = 1
    traded_m: float = 0.0
    log: list = field(default_factory=list)
    history: list = field(default_factory=lambda: [0.0])

    def __post_init__(self):
        self.rng = np.random.default_rng(self.seed)

    # What you hold
    def position_m(self, name: str) -> float:
        return self.units.get(name, 0.0) * self.mids[name] / 1e6

    def positions(self) -> dict:
        return {a: self.position_m(a) for a in self.units if abs(self.position_m(a)) > 1e-9}

    @property
    def total(self) -> float:
        """Cash plus the market value of everything you hold."""
        return self.cash + sum(u * self.mids[a] for a, u in self.units.items())

    # Price moves
    def _move(self, name: str, bps: float) -> float:
        change = self.mids[name] * bps / 1e4
        self.mids[name] += change
        return self.units.get(name, 0.0) * change

    def _pass_time(self):
        """The market does not wait: prices drift until the next client calls."""
        dt = float(self.rng.exponential(self.params.minutes_between_orders))
        self.minutes += dt
        for name in ASSETS:
            move = self.rng.normal(0, float(vol_bps(ASSETS[name], self.params, dt)))
            self.pnl["inventory"] += self._move(name, move)
        self.history.append(self.total)

    def _record(self, action: str, order: Order, size=0.0, quote=0.0, win=None, note="", spread=0.0):
        self.log.append({"day": self.day, "minute": round(self.minutes), "action": action, "asset": order.asset,
                         "client": order.client, "side": "Buy" if order.client_buys else "Sell",
                         "size_m": round(size, 2), "quote_bps": round(float(quote), 2),
                         "win_chance": None if win is None else round(float(win), 2),
                         "spread_usd": round(spread), "note": note})

    # What you can do
    def quote(self, order: Order, size_m: float, view: float = 0.0) -> Quote:
        return model_quote(ASSETS[order.asset], order.client_buys, size_m, self.position_m(order.asset),
                           self.params, view)

    def position_after(self, order: Order, size_m: float) -> float:
        return self.position_m(order.asset) + (-size_m if order.client_buys else size_m)

    def within_limit(self, order: Order, size_m: float) -> bool:
        after = self.position_after(order, size_m)
        return abs(after) <= MAX_POSITION or abs(after) < abs(self.position_m(order.asset))

    def show_quote(self, order: Order, size_m: float, quote_bps: float) -> dict:
        """Show the client a price. They deal, or they go elsewhere."""
        if not self.within_limit(order, size_m):
            raise ValueError(f"That would take {order.asset} past your ${MAX_POSITION:.0f}m limit.")
        p, asset = self.params, ASSETS[order.asset]
        win = float(win_probability(quote_bps, reference_quote(asset, size_m, p), p))
        if self.rng.random() >= win:
            self._record("Lost", order, size_m, quote_bps, win)
            self._pass_time()
            return {"dealt": False, "win_chance": win}

        mid, sign = self.mids[order.asset], (-1 if order.client_buys else 1)
        units = size_m * 1e6 / mid
        spread = size_m * USD_PER_BP_LOT * quote_bps
        self.units[order.asset] = self.units.get(order.asset, 0.0) + sign * units
        self.cash += -sign * units * mid + spread
        self.pnl["spread"] += spread
        self.traded_m += size_m

        # An informed client who is right moves the price their way, against you.
        adverse = 0.0
        if order.informed and self.rng.random() < p.toxic_flow_prob:
            jump = jump_bps(asset, p) * self.rng.uniform(0.5, 1.5) * (1 if order.client_buys else -1)
            whole_book = self._move(order.asset, jump)
            adverse = -size_m * USD_PER_BP_LOT * abs(jump)
            self.pnl["adverse"] += adverse
            self.pnl["inventory"] += whole_book - adverse
        self._record("Dealt", order, size_m, quote_bps, win, "Informed: price moved against you" if adverse else "",
                     spread)
        self._pass_time()
        return {"dealt": True, "win_chance": win, "spread": spread, "adverse": adverse}

    def decline(self, order: Order):
        self._record("Passed", order, order.size_m)
        self._pass_time()

    def hedge(self, name: str, fraction: float = 1.0) -> dict | None:
        """Trade out of some or all of a position in the market."""
        p, asset = self.params, ASSETS[name]
        units = self.units.get(name, 0.0) * fraction
        size = abs(units) * self.mids[name] / 1e6
        if size < 1e-9:
            return None
        # Latency cuts both ways: the price can move for or against you.
        delay_min = self.rng.uniform(0, p.latency_ms_max) / 60_000
        self.pnl["inventory"] += self._move(name, self.rng.normal(0, float(vol_bps(asset, p, delay_min))))
        slippage = self.rng.uniform(p.slippage_min, p.slippage_max) * asset.spread_bps
        cost_bps = 0.5 * asset.spread_bps + slippage + float(impact_bps(asset, size, p))
        cost = size * USD_PER_BP_LOT * cost_bps
        self.cash += units * self.mids[name] - cost
        self.units[name] -= units
        self.pnl["hedge"] -= cost
        self.history.append(self.total)
        return {"asset": name, "size_m": size, "cost_bps": cost_bps, "cost": cost,
                "side": "Sell" if units > 0 else "Buy"}

    def end_day(self) -> float:
        """Hold what you have overnight and take whatever gap you wake up to."""
        gap = 0.0
        for name in ASSETS:
            scale = ASSETS[name].daily_vol_bps * self.params.vol_multiplier * self.params.overnight_vol_scale
            gap += self._move(name, self.rng.normal(0, scale))
        self.pnl["overnight"] += gap
        self.day, self.minutes = self.day + 1, 0.0
        self.history.append(self.total)
        return gap


# ── Strategy test ──────────────────────────────────────────────────────────

def compare_models(asset_name: str, p: Params, sessions: int = 500, orders: int = 80, informed_share: float = 0.3,
                   seed: int = 1, models=tuple(MODELS)) -> dict:
    """Run every quoting model through the same simulated clients and prices.

    Each model sees identical orders, price moves and luck, so any difference in
    the results comes from the quotes. Positions past the limit are hedged back
    to flat, and whatever is left at the end is sold at the hedge cost.
    """
    asset, rng = ASSETS[asset_name], np.random.default_rng(seed)
    shape = (orders, sessions)
    buys = rng.random(shape) < 0.5
    size = np.clip(rng.lognormal(0.3, 0.6, shape), 0.25, 6.0)
    luck, informed = rng.random(shape), rng.random(shape) < informed_share
    right = informed & (rng.random(shape) < p.toxic_flow_prob)
    jump = jump_bps(asset, p) * rng.uniform(0.5, 1.5, shape)
    move = rng.standard_normal(shape) * vol_bps(asset, p, rng.exponential(p.minutes_between_orders, shape))

    results = {}
    for model in models:
        q, pnl = np.zeros(sessions), np.zeros(sessions)
        held, won = np.zeros(sessions), 0
        for t in range(orders):
            quote = model_quote(asset, buys[t], size[t], q, p, model=model).quote_bps
            dealt = luck[t] < win_probability(quote, reference_quote(asset, size[t], p), p)
            sign = np.where(buys[t], -1.0, 1.0)
            pnl += dealt * size[t] * quote * USD_PER_BP_LOT
            q = q + dealt * sign * size[t]
            pnl += q * (dealt & right[t]) * -sign * jump[t] * USD_PER_BP_LOT
            pnl += q * move[t] * USD_PER_BP_LOT
            over = np.abs(q) > MAX_POSITION
            pnl -= over * np.abs(q) * expected_hedge_cost(asset, np.abs(q), p) * USD_PER_BP_LOT
            q = np.where(over, 0.0, q)
            held, won = held + np.abs(q), won + dealt.sum()
        pnl -= np.abs(q) * expected_hedge_cost(asset, np.abs(q), p) * USD_PER_BP_LOT
        results[model] = {"pnl": pnl, "mean": pnl.mean(), "std": pnl.std(ddof=1),
                          "p5": np.percentile(pnl, 5), "p95": np.percentile(pnl, 95),
                          "loss_rate": (pnl < 0).mean(),
                          "avg_position": (held / orders).mean(), "win_rate": won / (orders * sessions)}
    return results
