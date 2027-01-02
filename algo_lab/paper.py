"""A fake money account that runs with the real markets: the rule takes every trade, you take the ones you want.
You can also make trades of your own, which are scored separately.

An order goes through at the first price published after it was made. That price is kept, because the feed only goes back
so far. Everything else is worked out from published prices each time. Rules are in NOTES.md, section 9.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import momentum, simple, stage

POTS, FEES = [1_000, 5_000, 10_000, 50_000, 100_000], [0.0, 1.0, 2.0, 5.0, 10.0]
RISK = 0.0025          # a normal month's move on one trade, as a share of the pot
RISKS = [0.001, 0.0015, 0.0025, 0.0035, 0.005]
WORST = 194.853         # normal months: the rule's worst fall on 13 commodities before 2015, from the test in NOTES.md
HOLDING = 0.03         # of the position's size a year, for keeping it open. A guess at a typical figure

# Yahoo's ticker for each market. FTSE 100, DAX, UK gilts and company bonds are funds that reinvest what they pay out.
KINDS = {"Commodities": {name: ticker for name, (_, ticker) in momentum.MARKETS.items()},
         "Equities": {"S&P 500": "ES=F", "Nasdaq 100": "NQ=F", "Russell 2000": "RTY=F", "FTSE 100": "VUKG.L", "DAX": "EXS1.DE", "Nikkei 225": "NKD=F",
                      "Moderna": "MRNA", "Merck": "MRK", "Eli Lilly": "LLY", "AstraZeneca": "AZN.L", "GSK": "GSK.L", "Nvidia": "NVDA", "Tesla": "TSLA",
                      "Apple": "AAPL", "JPMorgan": "JPM", "Shell": "SHEL.L", "Pharma fund": "PPH", "Biotech fund": "XBI"},
         "Bonds": {"US 10-year": "ZN=F", "US 30-year": "ZB=F", "UK gilts": "VGVA.L", "Safer company bonds": "LQDA.L", "Riskier company bonds": "IHYA.L"}}
MARKETS = {name: ticker for group in KINDS.values() for name, ticker in group.items()}
KIND = {name: kind for kind, group in KINDS.items() for name in group}
ADDED = pd.Timestamp("2026-12-27T15:00Z")          # when equities and bonds joined. Every market was shut
SIZES = {"Half": .5, "Normal": 1.0, "Double": 2.0, "Triple": 3.0}         # what you can trade. The rule is always on normal
ENOUGH_DAYS = 600      # closes the rule needs: a year to look back over, and more so it has a past
SIZE_DAYS = simple.NOISE_DAYS + 1             # closes needed to size a trade
MOST_ADDED = 30        # shares of your own choosing. Prices for each are loaded every minute
SETTLED = pd.Timedelta(hours=23)       # UTC. By then every one of these markets has its closing price


def kind_of(name: str) -> str:
    return KIND.get(name, "Equities")                        # anything you add is a share


def markets_in(account: dict | None) -> dict[str, dict[str, str]]:
    """Every market in this account by kind, with the shares you've added."""
    extra = {name: x["ticker"] for name, x in ((account or {}).get("extra") or {}).items()}
    return {kind: group | (extra if kind == "Equities" else {}) for kind, group in KINDS.items()}


def tickers(account: dict | None) -> dict[str, str]:
    return {name: ticker for group in markets_in(account).values() for name, ticker in group.items()}


def followed(name: str, account: dict) -> bool:
    """Whether the rule trades this one too. It leaves out shares you only added for an idea of your own."""
    return ((account.get("extra") or {}).get(name) or {}).get("rule", True)


def add(account: dict, name: str, ticker: str, now: pd.Timestamp, rule: bool = True):
    """Put a share in the account. If you go on to take the rule's trade in one that was only yours, the rule joins then."""
    if name in MARKETS:
        return
    extra = account.setdefault("extra", {})
    if name not in extra or (rule and not followed(name, account)):
        extra[name] = {"ticker": ticker, "added": now.isoformat(), "rule": rule}


def utc(when) -> pd.Timestamp:
    when = pd.Timestamp(when)
    return when.tz_localize("UTC") if when.tzinfo is None else when.tz_convert("UTC")


@dataclass
class Market:
    """daily has closing prices by date. bars has open and close through the day, by UTC start time, and can be empty.

    A future also has held: the same thing for the real contract a trade would be in, from contracts.py. lost means that didn't load.
    On held, rolls has each move to the next month as (when, old price over new price, old contract, new contract).
    """
    daily: pd.Series
    bars: pd.DataFrame
    held: Market | None = None
    lost: bool = False
    rolls: tuple = ()
    contract: str = ""

    def joined(self, times) -> np.ndarray:
        """What to multiply prices at these times by, so that a roll isn't a profit or a loss."""
        times, by = pd.DatetimeIndex(times), np.ones(len(times))
        for when, ratio, *_ in self.rolls:
            by = np.where(times >= when, by * ratio, by)
        return by

    @classmethod
    def at(cls, daily: pd.Series, bars: pd.DataFrame, now: pd.Timestamp) -> Market:
        """Only what was known by now. A day still trading isn't a close yet."""
        daily = daily[daily > 0].dropna()
        daily = daily[(daily.index.day_of_week < 5) & (daily.index.tz_localize("UTC") + SETTLED <= now)]
        return cls(daily, bars[bars.index <= now].dropna())

    @property
    def new(self) -> bool:
        """Too new for the rule to say anything."""
        return len(self.daily) < ENOUGH_DAYS

    def ready(self, closes: int) -> pd.Timestamp:
        """Roughly when it'll have this many closes."""
        return self.daily.index[-1] + pd.Timedelta(days=round((closes - len(self.daily)) * 365 / 252))

    def settled_at(self, k: int) -> pd.Timestamp:
        return self.daily.index[k].tz_localize("UTC") + SETTLED

    def marks(self) -> pd.Series:
        """The price through time: daily closes, then the prices through the day where there are any."""
        closes = pd.Series(self.daily.to_numpy(), self.daily.index.tz_localize("UTC") + SETTLED)
        if self.bars.empty:
            return closes
        return pd.concat([closes[closes.index < self.bars.index[0]], self.bars["Close"]])

    def fill(self, when: pd.Timestamp) -> tuple[pd.Timestamp, float] | None:
        """The first price published at or after an order. None if there hasn't been one yet."""
        if not self.bars.empty and self.bars.index[0] <= when:
            k = self.bars.index.searchsorted(when)
            return (self.bars.index[k], float(self.bars["Open"].iloc[k])) if k < len(self.bars) else None
        closes = self.marks()                                # nobody opened the page for so long that the bars have gone
        k = closes.index.searchsorted(when)
        return (closes.index[k], float(closes.iloc[k])) if k < len(closes) else None


class Fills:
    """Order prices, kept once known so they never change.

    Shares are the exception. After a split or a dividend, Yahoo rewrites every earlier price, so a kept one has to move with
    them. Each is saved with an earlier close, and moves by as much as that close has.
    """
    BACK = 5               # closes before the order, because the newest ones can get small corrections

    def __init__(self, kept: dict):
        self.kept, self.new = kept, False

    def get(self, name: str, market: Market, when: pd.Timestamp) -> tuple[pd.Timestamp, float] | None:
        key = f"{name}|{when.isoformat()}" + ("|held" if market.contract else "")
        if key in self.kept:
            at, price, *earlier = self.kept[key]
            if earlier and pd.Timestamp(earlier[0]) in market.daily.index:
                moved = float(market.daily[pd.Timestamp(earlier[0])]) / earlier[1]
                price *= moved if abs(moved - 1) > 1e-4 else 1
            return utc(at), price
        got = market.fill(when)
        if got:
            earlier = market.daily[market.daily.index.tz_localize("UTC") + SETTLED <= got[0]].iloc[:-self.BACK]
            shares = not MARKETS.get(name, "").endswith("=F") and len(earlier)
            self.kept[key], self.new = [got[0].isoformat(), got[1], *([str(earlier.index[-1].date()), float(earlier.iloc[-1])] if shares else [])], True
        return got


def reading(name: str, market: Market, account: dict) -> dict:
    """What the rule says now. Nothing at all if the market is too new, even if there's just enough to work out a number."""
    r = simple.now(market.daily, name, account["line"], account["cut"])
    if market.new:
        return r | {"side": 0.0, "steam": "–", "health": "–", "gone": None, "new": True, "wild": None, "warning": None, "shape": None}
    wild = stage.wildness(market.daily)
    return r | {"wild": wild, "warning": stage.warning(wild, r["side"], r["pace"]), "shape": stage.shape(market.daily, r["side"])}


def normal_month_worth(account: dict) -> float:
    """Pounds a normal month's move makes or loses on one trade."""
    return account.get("risk", RISK) * account["pot"]


# ── One trade ──────────────────────────────────────────────────────────────

def value(times: pd.DatetimeIndex, price: np.ndarray, way: float, size: float, fee: float, into: tuple, parts: list[tuple[float, tuple | None]], rolls: tuple = ()) -> tuple[np.ndarray, np.ndarray]:
    """Pounds made and costs paid by each time. parts are (share of the trade, when and where it got out, or None).

    Each roll in rolls sells one contract and buys another, so it pays the dealing cost twice, but no fee.
    """
    made, costs = np.zeros(len(times)), np.full(len(times), fee + size * simple.COST)
    for share, out in parts:
        gone = np.zeros(len(times), bool) if out is None else np.asarray(times >= out[0])
        worth = np.where(gone, out[1] if out else np.nan, price) / into[1]
        until = times if out is None else times.where(~gone, out[0])
        made += share * size * way * (worth - 1)
        costs += share * size * HOLDING * np.maximum(np.asarray((until - into[0]).total_seconds()), 0) / (365 * 86400)
        costs += np.where(gone, fee + share * size * simple.COST * worth, 0.0)
        for when, *_ in rolls:
            k = times.searchsorted(when)
            if into[0] < when and (out is None or when < out[0]) and k < len(times):
                costs += np.where(np.arange(len(times)) >= k, 2 * share * size * simple.COST * worth[k], 0.0)
    return made - costs, costs


def could_get(name: str, market: Market, fills: Fills, times: pd.DatetimeIndex, way: float, size: float, fee: float, into: tuple, first: tuple | None, target: float) -> np.ndarray:
    """Whether a take profit was really there to take at each close. Only futures can fail this.

    Their daily close and their prices through the day can be two different delivery months for a while, and trades are filled
    from the second. So the profit has to be there on both. One that has already gone through stays as it was.
    """
    fine = np.ones(len(times), bool)
    if not MARKETS.get(name, "").endswith("=F") or market.bars.empty:
        return fine
    k = market.bars.index.searchsorted(times) - 1                    # the last price before each close
    near = (k >= 0) & (times - market.bars.index[np.maximum(k, 0)] < pd.Timedelta(days=1)) & (market.bars.index[np.maximum(k, 0)] >= into[0])
    made, _ = value(times, market.bars["Close"].to_numpy()[np.maximum(k, 0)], way, size, fee, into, [(1.0, None)] if first is None else [(.5, first), (.5, None)])
    kept = np.array([f"{name}|{t.isoformat()}" in fills.kept for t in times])
    return ~near | (made >= target) | kept


def trade(name: str, market: Market, fills: Fills, account: dict, way: float, made: pd.Timestamp, leave: pd.Timestamp | None, half: pd.Timestamp | None = None,
          target: float = 0, times: float = 1.0) -> dict:
    """A trade from the order to now. times is how many normal sizes it is. leave is when the order to get out was made, and half when half was sold.

    follow in the account is when it started following real contracts. A trade that had already finished by then keeps its old prices.
    """
    order = (way, made, leave, half, target, times)
    if not account.get("follow") or market.held is None:
        return _trade(name, market, market, fills, account, *order)
    on = utc(account["follow"])
    if made < on:
        old = _trade(name, market, market, fills, account, *order)
        if old["status"] in ("Closed", "Cancelled") and (old["left"] or leave) <= on:
            return old
    return _trade(name, market, market.held, fills, account, *order)


def _trade(name: str, market: Market, priced: Market, fills: Fills, account: dict, way: float, made: pd.Timestamp, leave: pd.Timestamp | None, half: pd.Timestamp | None,
           target: float, times: float) -> dict:
    """market sizes the trade and priced is what it's bought and sold at. They're the same unless it follows a real contract."""
    real = lambda when: fills.get(name, priced, when)
    joined = lambda fill: fill and (fill[0], fill[1] * float(priced.joined([fill[0]])[0]))
    blank = {"path": None, "costs": 0.0, "half": None, "profit": 0.0, "left": None}
    into = real(made)
    if leave is not None and (into is None or leave <= into[0]):
        return blank | {"status": "Cancelled"}
    if into is None:
        return blank | {"status": "Waiting for a price"}
    before = market.daily[market.daily.index.tz_localize("UTC") + SETTLED <= made]
    size = times * normal_month_worth(account) / simple.normal_month(before)[-1]
    fee = account["fee"]
    first = real(half) if half is not None and (leave is None or half < leave) else None

    if target:                                              # looked at on each closing price, like the practice game
        closes = pd.Series(priced.daily.to_numpy(), priced.daily.index.tz_localize("UTC") + SETTLED)
        closes = closes[closes.index > into[0]]
        if len(closes):
            so_far, _ = value(closes.index, closes.to_numpy() * priced.joined(closes.index), way, size, fee, joined(into), [(1.0, None)] if first is None else [(.5, joined(first)), (.5, None)], priced.rolls)
            hit = np.flatnonzero((so_far >= target) & (True if priced.contract else could_get(name, market, fills, closes.index, way, size, fee, into, first, target)))
            if len(hit) and (leave is None or closes.index[hit[0]] < leave):
                leave = closes.index[hit[0]]
                if half is not None and half >= leave:
                    half = first = None
    out = real(leave) if leave is not None else None
    marks = priced.marks()
    marks = marks[marks.index > into[0]]
    at = pd.DatetimeIndex([into[0], *marks.index, *([out[0]] if out else []), *([first[0]] if first else [])]).unique().sort_values()
    price = pd.Series([joined(into)[1]], [into[0]])
    price = pd.concat([price, marks * priced.joined(marks.index)]).groupby(level=0).last().reindex(at, method="ffill").to_numpy()
    path, costs = value(at, price, way, size, fee, joined(into), [(1.0, joined(out))] if first is None else [(.5, joined(first)), (.5, joined(out))], priced.rolls)
    status = "Open" if leave is None else "Closed" if out else "Getting out"
    waiting = half is not None and first is None and (leave is None or half < leave)
    return {"status": status, "path": pd.Series(path, at), "costs": float(costs[-1]), "profit": float(path[-1]), "size": float(size), "in": into, "out": out, "left": leave,
            "half": "Sold half" if first else "Selling half" if waiting else None, "contract": priced.contract, "rolled": sum(into[0] < r[0] and (out is None or r[0] < out[0]) for r in priced.rolls)}


# ── The two accounts ───────────────────────────────────────────────────────

def stints(sides: np.ndarray) -> list[tuple[int, int | None, float]]:
    """Every stretch the rule spent on one side: the close it was seen at, the close it changed at, and which side."""
    seen = np.flatnonzero(np.diff(sides, prepend=0.0))
    return [(int(a), int(b) if b is not None else None, float(sides[a])) for a, b in zip(seen, [*seen[1:], None]) if sides[a]]


def rules_trades(name: str, market: Market, fills: Fills, account: dict) -> list[dict]:
    """The rule joins everything it's already in when the account opens, and then takes every new signal."""
    opened, out = utc(account["opened"]), []
    if not followed(name, account):
        return out
    if kind_of(name) != "Commodities":                       # accounts opened before these were added get them from then on
        opened = max(opened, ADDED)
    if name in (account.get("extra") or {}):
        opened = max(opened, utc(account["extra"][name]["added"]))
    for seen, change, way in stints(simple.side(market.daily, line=account["line"]).to_numpy()):
        leave = None if change is None else market.settled_at(change)
        if leave is None or leave > opened:
            joined = max(market.settled_at(seen), opened)
            t = trade(name, market, fills, account, way, joined, leave)
            out.append({"market": name, "side": way, **t, **rechecked(name, market, fills, account, way, joined, leave, t["profit"])})
    return out


def rechecked(name: str, market: Market, fills: Fills, account: dict, way: float, joined: pd.Timestamp, leave: pd.Timestamp | None, made: float) -> dict:
    """The same trade if the rule got out once its momentum had gone, and never joined one where it already had."""
    times, bad = market.daily.index.tz_localize("UTC") + SETTLED, simple.against(market.daily, way)
    before = np.flatnonzero(times <= joined)
    if len(before) and bad[before[-1]]:
        return {"checked": 0.0, "stopped": True}
    went = np.flatnonzero(bad & (times > joined))
    if not len(went) or (leave is not None and leave <= times[went[0]]):
        return {"checked": made, "stopped": False}
    return {"checked": trade(name, market, fills, account, way, joined, times[went[0]])["profit"], "stopped": True}


def fading(readings: dict[str, dict], account: dict, r: dict) -> list[tuple[str, dict]]:
    """Trades you're in with the rule where the momentum has gone, with the newest first."""
    found = [(m, standing(m, x, account, r)[1]) for m, x in readings.items() if x["side"] and x["health"] in (simple.GONE, simple.FLIPPED)]
    return sorted(((m, t) for m, t in found if t is not None and state(t) not in ("Out", "Getting out")), key=lambda x: readings[x[0]]["gone"] or pd.Timestamp.min, reverse=True)


def your_trade(market: Market, fills: Fills, account: dict, order: dict) -> dict:
    """One trade you took. It ends when you say so, when your take profit is hit, or when the rule changes its mind.

    The rule can't end one that was your own idea. ended says which of those did it. normal is what it would have made at normal size."""
    made, times = utc(order["made"]), market.daily.index.tz_localize("UTC") + SETTLED
    sides = simple.side(market.daily, line=account["line"]).to_numpy()
    changed = np.flatnonzero((sides != order["side"]) & (times > made))
    leave = [times[changed[0]]] if len(changed) and not order.get("own") else []
    leave += [utc(order["out"])] if order.get("out") else []
    half = utc(order["half"]) if order.get("half") else None
    target, size = account["target"] / simple.WORTH * normal_month_worth(account), order.get("size", 1.0)
    at = lambda n: trade(order["market"], market, fills, account, order["side"], made, min(leave, default=None), half, n * target, n)
    t = at(size)
    ended = None if t["left"] is None else "you" if order.get("out") and t["left"] == utc(order["out"]) else "rule" if leave and t["left"] == min(leave) else "target"
    return t | {"ended": ended, "pounds": t.get("size"), "size": size, "normal": t["profit"] if size == 1 else at(1.0)["profit"]}


def ready(markets: dict[str, Market], account: dict) -> dict[str, Market]:
    """Without any whose real contract didn't load, so a trade never jumps back to the other prices for a minute."""
    return {n: m for n, m in markets.items() if not (m.lost and account.get("follow"))}


def both_ways(markets: dict[str, Market], account: dict, now: pd.Timestamp) -> tuple[dict, dict]:
    """Everything as it is, and as it would be following real contracts from now. Neither touches the account."""
    known = {n: m for n, m in markets.items() if not m.lost}
    return tuple(results(known, copy.deepcopy(account) | extra, now) for extra in ({}, {"follow": now.isoformat()}))


def curve(trades: list[dict], opened: pd.Timestamp, now: pd.Timestamp, pot: float) -> pd.Series:
    """The account's value through time, starting from the pot."""
    out = pd.Series([pot, pot], [opened, now], dtype=float)
    paths = [t["path"] for t in trades if t["path"] is not None]
    if paths:
        total = pd.concat(paths, axis=1).sort_index().ffill().fillna(0.0).sum(axis=1) + pot
        out = pd.concat([out.iloc[:1], total[total.index > opened], pd.Series([total.iloc[-1]], [max(now, total.index[-1])])])
    return out.groupby(level=0).last()


def results(markets: dict[str, Market], account: dict, now: pd.Timestamp) -> dict:
    """Both accounts right now. New order prices are added to account["fills"], and changed says if there were any."""
    fills, opened = Fills(account["fills"]), utc(account["opened"])
    rule = [t for name, m in markets.items() for t in rules_trades(name, m, fills, account)]
    yours = [{**o, **(your_trade(markets[o["market"]], fills, account, o) if o["took"] else {"status": "Skipped", "path": None, "costs": 0.0, "profit": 0.0, "normal": 0.0})}
             for o in account["orders"] if o["market"] in markets]
    you, theirs = (curve(t, opened, now, account["pot"]) for t in (yours, rule))
    return {"yours": yours, "rule_trades": rule, "curves": pd.DataFrame({"you": you, "rule": theirs}).sort_index().ffill(), "you": float(you.iloc[-1]),
            "rule": float(theirs.iloc[-1]), "costs": sum(t["costs"] for t in yours), "rule_costs": sum(t["costs"] for t in rule), "changed": fills.new,
            "judgement": float(sum(t["normal"] for t in yours if not t.get("own"))) + account["pot"] - float(theirs.iloc[-1]),
            "sizing": float(sum(t["profit"] - t["normal"] for t in yours)),
            "checked": float(sum(t["checked"] for t in rule)), "stopped": sum(t["stopped"] for t in rule),
            "picks": float(sum(t["profit"] for t in yours if not t.get("own"))), "own": float(sum(t["profit"] for t in yours if t.get("own"))),
            "sharpe": {"you": sharpe(you, account["pot"], now), "rule": sharpe(theirs, account["pot"], now)},
            "missing": sorted(set(tickers(account)) - set(markets))}


SHARPE_DAYS = 21       # trading days before a Sharpe ratio is shown


def sharpe(value: pd.Series, pot: float, now: pd.Timestamp) -> dict:
    """What an account made for the risk it took, from its value at the end of each trading day. Interest isn't taken off.

    low and high are where the real one probably is, 95% of the time. years is how long this one would take to be more than luck.
    """
    ends = value.groupby(value.index.floor("D")).last()
    days = pd.bdate_range(ends.index[0], now.floor("D"), tz="UTC")
    done = ends.reindex(ends.index.union(days)).ffill().reindex(days)
    done = done[done.index + SETTLED <= now]                         # a day still trading isn't finished
    moves = pd.concat([pd.Series([pot]), done]).diff().iloc[1:].to_numpy() / pot
    out = {"days": len(moves), "sharpe": None, "low": None, "high": None, "years": None}
    if len(moves) < SHARPE_DAYS or not moves.std() > 1e-9:
        return out
    got, error = float(moves.mean() / moves.std(ddof=1) * np.sqrt(252)), np.sqrt(252 / len(moves))
    return out | {"sharpe": got, "low": got - 1.96 * error, "high": got + 1.96 * error, "years": (1.96 / got) ** 2 if got > 0 else None}


def by_kind(r: dict) -> list[dict]:
    """What each kind of market has made: your picks from the rule's trades, your own ideas, and the rule. Adds up to exactly the two accounts."""
    total = lambda trades, kind: float(sum(t["profit"] for t in trades if kind_of(t["market"]) == kind))
    picks, own = ([t for t in r["yours"] if bool(t.get("own")) == mine] for mine in (False, True))
    return [{"kind": kind, "picks": total(picks, kind), "own": total(own, kind), "rule": total(r["rule_trades"], kind)} for kind in KINDS]


def answers(name: str, reading: dict, account: dict) -> list[dict]:
    """What you've said about the trade the rule is in now, oldest first."""
    return [o for o in account["orders"] if o["market"] == name and not o.get("own") and o["side"] == reading["side"] and utc(o["made"]) >= utc(reading["since"]) + SETTLED]


def standing(name: str, reading: dict, account: dict, r: dict) -> tuple[str, dict | None]:
    """Where you are with the trade the rule is in now, and your latest trade in it."""
    said = answers(name, reading, account)
    if not said:
        return "No signal" if not reading["side"] else "Your call" if followed(name, account) else "Own only", None
    if not said[-1]["took"]:
        return "Skipped", None
    t = next(t for t in r["yours"] if t["market"] == name and t["made"] == said[-1]["made"] and not t.get("own"))
    return state(t), t


def state(t: dict) -> str:
    return {"Waiting for a price": "Order in", "Open": t.get("half") or "In", "Getting out": "Getting out"}.get(t["status"], "Out")


def own_idea(name: str, r: dict) -> dict | None:
    """Your own trade in this market, if there's one on. Only one at a time."""
    return next((t for t in r["yours"] if t["market"] == name and t.get("own") and state(t) != "Out"), None)


def undecided(readings: dict[str, dict], account: dict) -> list[str]:
    """Trades the rule is in that you haven't taken or skipped yet. The newest signal is first."""
    return sorted((m for m, r in readings.items() if r["side"] and followed(m, account) and not answers(m, r, account)), key=lambda m: readings[m]["age"])


def open_account(pot: float, fee: float, line: float, cut: float, target: float, now: pd.Timestamp, attempt: int = 1, risk: float = RISK, extra: dict | None = None) -> dict:
    """Settings are locked from here until the simulation ends."""
    return {"pot": pot, "fee": fee, "line": line, "cut": cut, "target": target, "risk": risk, "opened": now.isoformat(), "attempt": attempt, "locked": True, "follow": now.isoformat(),
            "extra": dict(extra or {}), "orders": [], "fills": {}}


def locked(account: dict | None) -> bool:
    """Accounts opened before there was a lock count as locked once a trade was taken."""
    return bool(account) and account.get("locked", any(o["took"] for o in account["orders"]))


def record(account: dict, r: dict, now: pd.Timestamp) -> dict | None:
    """What to keep when a simulation ends. None if nothing of yours ever went through, because then there's nothing to learn from it."""
    traded = [t for t in r["yours"] if t["path"] is not None]
    if not traded:
        return None
    return {k: account.get(k, RISK) for k in ("pot", "fee", "line", "cut", "target", "risk", "opened")} | {
        "ended": now.isoformat(), "you": round(r["you"], 2), "rule": round(r["rule"], 2), "own": round(r["own"], 2), "trades": len(traded),
        "sharpe": {k: None if x["sharpe"] is None else round(x["sharpe"], 2) for k, x in r["sharpe"].items()}}
