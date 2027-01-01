"""The lessons: short quant ideas, each with something to play with, today's numbers, and a place in the app to use it. Plain Python, no Streamlit.

Written once and checked by tests, not by AI, because a wrong sum is hard to spot while you're still learning it.
In each question the first option is the right one. The page shuffles them.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import quant as Q

TOPICS = ("Probability and bet sizing", "Rates maths", "Signals and backtests", "Options and volatility")


@dataclass(frozen=True)
class Slider:
    key: str
    label: str
    low: float
    high: float
    start: float
    step: float
    unit: str = ""


@dataclass
class Picture:
    """What to draw, and what it says. lines are (name, x, y, style), where style is line, dash or dots."""
    says: str
    lines: list = field(default_factory=list)
    bars: dict = field(default_factory=dict)
    x: str = ""
    y: str = ""
    unit: str = ""
    at: float | None = None                                      # a mark on the x axis, for where the slider is
    fmt: str = ".2f"


@dataclass(frozen=True)
class Choice:
    ask: str
    options: tuple[str, ...]                                     # the right one first
    why: str


@dataclass(frozen=True)
class Sum:
    """A question with a number for an answer."""
    ask: str
    answer: float
    within: float
    unit: str
    why: str


@dataclass(frozen=True)
class Use:
    say: str
    button: str
    page: str
    query: tuple = ()


@dataclass
class Now:
    """Today's numbers, for the examples. Anything that didn't load is missing."""
    uk: dict = field(default_factory=dict)                       # tenor: yield in %
    uk_day: str = ""
    market: str = "S&P 500"                                      # the one you trade most
    closes: pd.Series | None = None
    shares: pd.Series | None = None                              # S&P 500
    vix: float | None = None


@dataclass(frozen=True)
class Lesson:
    slug: str
    name: str
    topic: str
    asks: str
    idea: tuple[str, ...]
    rule: str
    sliders: tuple[Slider, ...]
    draw: Callable[[dict], Picture]
    use: Use
    questions: tuple[Choice, ...]
    sum: Callable[[np.random.Generator], Sum]
    example: Callable[[Now], str] | None = None
    needs: tuple[str, ...] = ()


def pct(x: float, places: int = 0) -> str:
    return f"{x * 100:.{places}f}%"


def pounds(x: float) -> str:
    return f"{'-' if round(x) < 0 else ''}£{abs(x):,.0f}"


def pick(rng, *values):
    return values[int(rng.integers(len(values)))]


# ── Probability and bet sizing ─────────────────────────────────────────────

def draw_ev(v):
    win, pays, cost = v["win"] / 100, v["pays"], v["cost"]
    each, n = Q.expected(win, pays, cost), np.arange(0, 201)
    rng = np.random.default_rng(4)
    runs = [np.insert(np.cumsum(np.where(rng.random(200) < win, pays, -1) - cost), 0, 0) for _ in range(3)]
    says = f"On average you {'make' if each >= 0 else 'lose'} {abs(each):.2f} for every 1 you risk. You need to win {pct(Q.break_even(pays, cost))} of the time to break even, and you're winning {pct(win)}."
    return Picture(says, [("Average", n, each * n, "dash"), *[(f"Run {k + 1}", n, r, "line") for k, r in enumerate(runs)]], x="Bets made", y="Total won, in units risked", fmt=".1f")


def sum_ev(rng):
    win, up, down = pick(rng, 30, 40, 45, 55, 60), int(rng.integers(2, 9)) * 50, int(rng.integers(2, 7)) * 50
    a = win / 100 * up - (1 - win / 100) * down
    return Sum(f"A trade wins {win}% of the time. A win makes £{up} and a loss costs £{down}. What's the average result per trade, in pounds?", a, .5, "£",
               f"{win / 100:g} × {up} − {1 - win / 100:g} × {down} = {a:g}.")


def draw_bayes(v):
    before, hit, false = v["before"] / 100, v["hit"] / 100, v["false"] / 100
    after = Q.updated(before, hit, false)
    quiet = before * (1 - hit) / (before * (1 - hit) + (1 - before) * (1 - false))
    real, wrong = before * hit * 1000, (1 - before) * false * 1000
    return Picture(f"In 1,000 cases the signal goes off {real + wrong:.0f} times. {real:.0f} of those are real and {wrong:.0f} are false alarms, so a signal is right {pct(after)} of the time.",
                   bars={"Before": before * 100, "After a signal": after * 100, "After no signal": quiet * 100}, y="Chance it's real", unit="%", fmt=".0f")


def sum_bayes(rng):
    before, hit, false = pick(rng, 5, 10, 20, 25), pick(rng, 60, 80, 90), pick(rng, 10, 20, 30)
    a = Q.updated(before / 100, hit / 100, false / 100) * 100
    real, wrong = before * hit / 100, (100 - before) * false / 100
    return Sum(f"{before}% of setups are real. Your signal catches {hit}% of the real ones, and goes off on {false}% of the others. It's just gone off. What's the chance it's real, in %?", a, 1, "%",
               f"Out of 100 setups, {real:g} real ones set it off and so do {wrong:g} others. {real:g} ÷ {real + wrong:g} = {a:.1f}%.")


def draw_luck(v):
    n, rate = int(v["n"]), v["rate"] / 100
    counts = np.unique(np.round(np.geomspace(5, 500, 70)).astype(int))
    bands = np.array([Q.likely_range(rate, int(k)) for k in counts]) * 100
    low, high = Q.likely_range(rate, n)
    verdict = "That includes 50%, so it could be a coin flip." if low < .5 < high else "That leaves out 50%, so it's hard to put down to luck alone."
    return Picture(f"After {n} trades at a {pct(rate)} win rate, the true rate could be anywhere from {pct(low)} to {pct(high)}. {verdict}",
                   [("Highest it could be", counts, bands[:, 1], "line"), ("Lowest it could be", counts, bands[:, 0], "line"), ("Coin flip", counts, np.full(len(counts), 50.0), "dash")],
                   x="Trades", y="True win rate", unit="%", at=n, fmt=".0f")


def sum_luck(rng):
    n = pick(rng, 16, 25, 36, 64, 100, 144, 400)
    a = math.sqrt(n) / 2
    return Sum(f"You flip a fair coin {n} times. What's the standard deviation of the number of heads?", a, .05, "", f"It's √(n × ½ × ½), which is √{n} ÷ 2 = {a:g}. Two of those either side covers about 95% of results.")


def draw_kelly(v):
    win, pays, size = v["win"] / 100, v["pays"], v["size"] / 100
    best = Q.kelly(win, pays)
    sizes = np.linspace(0, .95, 96)
    mine = float(Q.growth(size, win, pays))
    top = float(Q.growth(best, win, pays))
    if not best:
        says = "This bet loses on average, so the right size is nothing. No way of sizing it can fix that."
    else:
        says = (f"The fastest growth comes from risking {pct(best)} of the pot. At {pct(size)}, "
                + (f"you'd get {pct(max(mine, 0) / top)} of that growth." if mine > 0 else "the pot shrinks over time, even though each bet is in your favour."))
    keep = Q.growth(sizes, win, pays) > -.25
    return Picture(says, [("Growth", sizes[keep] * 100, Q.growth(sizes, win, pays)[keep] * 100, "line")], x="Share of the pot risked each time, %", y="Growth per bet", unit="%", at=size * 100)


def sum_kelly(rng):
    win, pays = pick(rng, 50, 55, 60), pick(rng, 1.5, 2, 3)
    a = Q.kelly(win / 100, pays) * 100
    return Sum(f"A bet wins {win}% of the time and pays {pays:g} times what you risk. What share of your pot does Kelly say to risk, in %?", a, .6, "%",
               f"Chance of winning minus chance of losing ÷ payoff: {win / 100:g} − {1 - win / 100:g} ÷ {pays:g} = {a / 100:.3f}, so {a:.1f}%. Most people use half of it or less.")


# ── Rates maths ────────────────────────────────────────────────────────────

def draw_dv01(v):
    years, rate = int(v["years"]), v["rate"] / 100
    span = np.arange(1, 31)
    mine = Q.dv01(10e6, rate, years)
    return Picture(f"£10m of a {years}-year bond at {v['rate']:.2f}% gains or loses about {pounds(mine)} for each basis point. A 10bp rise in yields would cost about {pounds(mine * 10)}.",
                   [("DV01 of £10m", span, [Q.dv01(10e6, rate, t) for t in span], "line")], x="Years to maturity", y="£ per basis point", at=years, fmt=",.0f")


def now_dv01(n: Now):
    if not {"2Y", "10Y"} <= set(n.uk):
        return ""
    two, ten = Q.dv01(10e6, n.uk["2Y"] / 100, 2), Q.dv01(10e6, n.uk["10Y"] / 100, 10)
    return f"The 10-year gilt yielded {n.uk['10Y']:.2f}% on {n.uk_day}. £10m of a new one would have a DV01 of about {pounds(ten)}. The same amount of a 2-year has one of about {pounds(two)}, so the 10-year is {ten / two:.1f} times as risky for the same money."


def sum_dv01(rng):
    d, bp = int(rng.integers(2, 20)) * 500, int(rng.integers(3, 26))
    up = bool(rng.integers(2))
    a = -d * bp if up else d * bp
    return Sum(f"You own gilts with a DV01 of £{d:,}. Yields {'rise' if up else 'fall'} {bp}bp. Roughly what's your profit, in pounds? Use a minus for a loss.", a, 1, "£",
               f"£{d:,} × {bp} = £{d * bp:,}. Prices go the opposite way to yields, so that's a {'loss' if up else 'gain'}.")


def draw_convexity(v):
    years, move = int(v["years"]), v["move"]
    rate, moves = .05, np.arange(-300, 301, 10)
    real = lambda m: Q.price(rate, rate + m / 10_000, years) - 100
    line = lambda m: -Q.duration(rate, years) * m / 100
    gap = real(move) - line(move)
    return Picture(f"For a {years}-year bond at 5%, a {move:+.0f}bp move changes the price by {real(move):+.2f}. DV01 alone says {line(move):+.2f}. The {abs(gap):.2f} difference is convexity, and it's in the owner's favour both ways.",
                   [("Real price change", moves, [real(m) for m in moves], "line"), ("What DV01 says", moves, [line(m) for m in moves], "dash")], x="Move in yields, bp", y="Price change, per 100", at=move)


def sum_convexity(rng):
    d, c, bp = pick(rng, 8, 12, 15, 16), pick(rng, 80, 200, 300), pick(rng, 50, 100, -100)
    a = -d * bp / 100 + .5 * c * (bp / 10_000) ** 2 * 100
    return Sum(f"A bond has a duration of {d} and a convexity of {c}. Yields move {bp:+d}bp. What's the % change in price?", a, .06, "%",
               f"−{d} × {bp / 100:g}% is {-d * bp / 100:g}%. Add ½ × {c} × {bp / 10_000:g}², which is {.5 * c * (bp / 10_000) ** 2 * 100:+.2f}%. That makes {a:.2f}%.")


def draw_curve(v):
    two, ten = v["two"], v["ten"]
    d2, d10 = Q.dv01(10e6, .045, 2), Q.dv01(10e6, .05, 10)
    weighted, equal = d10 * (ten - two), d10 * ten - d2 * two
    return Picture(f"The curve {'steepened' if ten > two else 'flattened' if ten < two else 'did not change'}{f' by {abs(ten - two):.0f}bp' if ten != two else ''}. Weighted by DV01 the steepener makes {pounds(weighted)}. With £10m on each side it makes {pounds(equal)}, because most of that is just a bet on the 10-year.",
                   bars={"Weighted by DV01": weighted, "£10m each side": equal}, y="Profit, £", fmt=",.0f")


def now_curve(n: Now):
    if not {"2Y", "10Y"} <= set(n.uk):
        return ""
    ratio = Q.dv01(1, n.uk["10Y"] / 100, 10) / Q.dv01(1, n.uk["2Y"] / 100, 2)
    return f"With gilt yields from {n.uk_day}, you'd need about £{ratio * 10:.0f}m of 2-year gilts to balance £10m of 10-year gilts. UK 2s10s is {(n.uk['10Y'] - n.uk['2Y']) * 100:.0f}bp."


def sum_curve(rng):
    near, far, size = pick(rng, 185, 190, 200), pick(rng, 760, 800, 820), pick(rng, 10, 25, 50)
    a = size * far / near
    return Sum(f"£1m of a 2-year has a DV01 of £{near}, and £1m of a 10-year has one of £{far}. You sell £{size}m of 10-years. How many £m of 2-years do you buy so a parallel move doesn't matter?", a, a * .01, "£m",
               f"Match the DV01s: {size} × {far} ÷ {near} = {a:.1f}.")


def draw_forward(v):
    near, far = v["two"] / 100, v["five"] / 100
    f = Q.forward(near, 2, far, 5)
    return Picture(f"A 2-year at {v['two']:.2f}% and a 5-year at {v['five']:.2f}% together imply a 3-year rate of {pct(f, 2)} starting in two years. If you think it'll be lower than that, the 5-year is the better buy.",
                   bars={"2-year now": v["two"], "5-year now": v["five"], "3-year, in 2 years": f * 100}, y="Rate", unit="%")


def now_forward(n: Now):
    if not {"2Y", "5Y"} <= set(n.uk):
        return ""
    f = Q.forward(n.uk["2Y"] / 100, 2, n.uk["5Y"] / 100, 5)
    return f"Gilts on {n.uk_day}: {n.uk['2Y']:.2f}% for two years and {n.uk['5Y']:.2f}% for five. That implies {pct(f, 2)} for the three years after the first two."


def sum_forward(rng):
    one, two = pick(rng, 3.5, 4, 4.5, 5), pick(rng, 3.75, 4.25, 4.75)
    a = Q.forward(one / 100, 1, two / 100, 2) * 100
    return Sum(f"A 1-year rate is {one:g}% and a 2-year rate is {two:g}%. Roughly what 1-year rate do they imply in a year's time, in %?", a, .06, "%",
               f"Two years at {two:g}% has to match one year at {one:g}% and then the answer. The quick way is 2 × {two:g} − {one:g} = {2 * two - one:g}%, which is close to the exact {a:.2f}%.")


# ── Signals and backtests ──────────────────────────────────────────────────

def draw_noise(v):
    window, noise, n = int(v["window"]), v["noise"], 400
    t = np.arange(n)
    true = 2 * np.sin(2 * np.pi * t / 200)
    seen = true + np.random.default_rng(7).normal(0, noise, n)
    return Picture(f"Averaging {window} days cuts the noise to about {pct(1 / math.sqrt(window))} of what it was, but what you see is about {(window - 1) / 2:.0f} days old. Less noise always costs you time.",
                   [("What you see", t, seen, "dots"), ("The real signal", t, true, "dash"), (f"{window}-day average", t, Q.smoothed(seen, window), "line")], x="Day", y="Level", fmt=".1f")


def sum_noise(rng):
    n = pick(rng, 4, 9, 16, 25, 100)
    return Sum(f"You average {n} readings with independent noise. What's the noise left, as a % of one reading's?", 100 / math.sqrt(n), .5, "%", f"Independent noise falls with the square root of the count: 1 ÷ √{n} = {1 / math.sqrt(n):.2f}.")


def draw_beta(v):
    r, ratio = v["link"], v["ratio"]
    rng = np.random.default_rng(3)
    a, b = rng.normal(size=250), rng.normal(size=250)
    y = ratio * (r * a + math.sqrt(1 - r * r) * b)
    ends = np.array([-3.0, 3.0])
    return Picture(f"Beta is {r * ratio:.2f}: when the hedge moves 1%, yours moves about {r * ratio:.2f}% with it. Even a perfect-sized hedge leaves {pct(math.sqrt(1 - r * r))} of your risk.",
                   [("Each day", a, y, "dots"), ("Beta", ends, ends * r * ratio, "line")], x="The hedge's daily move, %", y="Your market's daily move, %")


def now_beta(n: Now):
    if n.closes is None or n.shares is None or n.market == "S&P 500":
        return ""
    both = pd.concat([n.closes, n.shares], axis=1, join="inner").dropna().pct_change().dropna().tail(60)
    if len(both) < 40:
        return ""
    x, y = both.iloc[:, 1], both.iloc[:, 0]
    r, beta = y.corr(x), y.cov(x) / x.var()
    return f"Over the last 60 days both traded, {n.market} had a correlation of {r:+.2f} with the S&P 500 and a beta of {beta:.2f}. Hedging it with the S&P would have left about {pct(math.sqrt(1 - r * r))} of the risk."


def sum_beta(rng):
    r, mine, hedge = pick(rng, .4, .5, .6, .8), pick(rng, 1.5, 2, 3), pick(rng, 1, 1.25)
    return Sum(f"Your share moves {mine:g}% on a normal day, the index moves {hedge:g}%, and their correlation is {r:g}. What's the share's beta?", r * mine / hedge, .02, "",
               f"Correlation × your volatility ÷ the index's: {r:g} × {mine:g} ÷ {hedge:g} = {r * mine / hedge:.2f}.")


def draw_sharpe(v):
    sharpe, vol, years = v["sharpe"], v["vol"] / 100, 5
    t = np.arange(0, years * Q.DAYS + 1)
    rng = np.random.default_rng(11)
    runs = [np.insert(np.cumsum(rng.normal(sharpe * vol / Q.DAYS, vol / math.sqrt(Q.DAYS), len(t) - 1)), 0, 0) * 100 for _ in range(3)]
    return Picture(f"A Sharpe of {sharpe:.1f} loses money in about {pct(Q.normal(-sharpe))} of years, and over five years about {pct(Q.normal(-sharpe * math.sqrt(5)))} of the time. These three runs have exactly the same edge.",
                   [("Average", t / Q.DAYS, sharpe * vol * t / Q.DAYS * 100, "dash"), *[(f"Run {k + 1}", t / Q.DAYS, r, "line") for k, r in enumerate(runs)]], x="Years", y="Total return above cash", unit="%", fmt=".0f")


def sum_sharpe(rng):
    made, cash, vol = pick(rng, 9, 10, 12, 14), pick(rng, 3, 4), pick(rng, 5, 8, 10, 12)
    a = (made - cash) / vol
    return Sum(f"A strategy made {made}% a year while cash paid {cash}%. Its volatility was {vol}% a year. What's its Sharpe ratio?", a, .02, "", f"({made} − {cash}) ÷ {vol} = {a:.2f}.")


def draw_overfit(v):
    tries, years = int(v["tries"]), v["years"]
    counts = np.unique(np.round(np.geomspace(1, 500, 30)).astype(int))
    best = Q.best_of(tries) / math.sqrt(years)
    return Picture(f"Test {tries} rule{'s' if tries > 1 else ''} that {'do' if tries > 1 else 'does'} nothing on {years:.0f} years of data, and the best will show a Sharpe of about {max(best, 0):.1f} by pure luck. To believe a real one, it has to beat that.",
                   [("Best of them, by luck", counts, [Q.best_of(int(k)) / math.sqrt(years) for k in counts], "line")], x="Rules tried", y="Sharpe ratio", at=tries)


def sum_overfit(rng):
    n = pick(rng, 5, 10, 14, 20, 50)
    a = (1 - .95 ** n) * 100
    return Sum(f"You test {n} useless rules, and each has a 5% chance of passing by luck. What's the chance at least one passes, in %?", a, 1, "%", f"All {n} fail with chance 0.95^{n} = {.95 ** n:.2f}, so at least one passes {a:.0f}% of the time.")


# ── Options and volatility ─────────────────────────────────────────────────

def draw_vol(v):
    daily, days = v["daily"], int(v["days"])
    t = np.arange(0, 251)
    return Picture(f"At {daily:.1f}% a day, a normal move over {days} day{'s' if days > 1 else ''} is {daily * math.sqrt(days):.1f}% either way, not {daily * days:.0f}%. Over a year it's about {daily * math.sqrt(Q.DAYS):.0f}%.",
                   [("Two in three end inside this", t, daily * np.sqrt(t), "line"), ("and above this", t, -daily * np.sqrt(t), "line")], x="Trading days", y="Move", unit="%", at=days, fmt=".1f")


def now_vol(n: Now):
    if n.closes is None or len(n.closes) < 70:
        return ""
    daily = n.closes.pct_change().dropna().tail(60).std() * 100
    return f"{n.market} has moved about {daily:.1f}% on a normal day over the last 60. That makes a normal month about {daily * math.sqrt(21):.1f}% and a normal year about {daily * math.sqrt(Q.DAYS):.0f}%."


def sum_vol(rng):
    daily, days = pick(rng, .5, .8, 1, 1.5, 2), pick(rng, 4, 9, 16, 25, 100)
    a = daily * math.sqrt(days)
    return Sum(f"A market moves {daily:g}% on a normal day. What's a normal move over {days} days, in %?", a, .05, "%", f"{daily:g} × √{days} = {a:g}. Volatility grows with the square root of time.")


def draw_option(v):
    vol, years, strike = v["vol"] / 100, v["days"] / 365, v["strike"]
    spots = np.linspace(70, 130, 121)
    c = Q.call(100, strike, vol, years)["price"]
    return Picture(f"With the market at 100, a {strike:.0f} call lasting {v['days']:.0f} days costs about {c:.2f}. It has to end above {strike + c:.2f} to make money. {max(100 - strike, 0):.2f} of the price is what it'd pay today, and the rest is for time.",
                   [("Worth now", spots, [Q.call(s, strike, vol, years)["price"] for s in spots], "line"), ("Worth on the last day", spots, np.maximum(spots - strike, 0), "dash")], x="Market price", y="Value of the call", at=100)


def sum_option(rng):
    strike, cost, end = 100, pick(rng, 3, 4, 5), pick(rng, 95, 102, 106, 110, 115)
    a = max(end - strike, 0) - cost
    return Sum(f"You buy a {strike} call for {cost}. The market ends at {end}. What's your profit? Use a minus for a loss.", a, .01, "", f"It pays {max(end - strike, 0)} and cost {cost}, so {a:+d}. You can never lose more than the {cost} you paid.")


def draw_greeks(v):
    spot, days, vol = v["spot"], v["days"], v["vol"] / 100
    spots = np.linspace(80, 120, 161)
    g = Q.call(spot, 100, vol, days / 365)
    return Picture(f"Delta is {g['delta']:.2f}, so selling {g['delta'] * 100:.0f} units hedges 100 calls. If the market rises by 1, delta goes up by about {g['gamma']:.2f} and you'd sell {g['gamma'] * 100:.0f} more. Waiting a day costs {abs(g['theta']):.3f} a call.",
                   [(f"{days:.0f} days left", spots, [Q.call(s, 100, vol, days / 365)["delta"] for s in spots], "line"), ("2 days left", spots, [Q.call(s, 100, vol, 2 / 365)["delta"] for s in spots], "dash")],
                   x="Market price, for a 100 call", y="Delta", at=spot)


def sum_greeks(rng):
    n, delta, gamma, move = pick(rng, 100, 200, 500), pick(rng, .4, .5, .6), pick(rng, .02, .04, .05), pick(rng, 1, 2, 3)
    a = n * (delta + gamma * move)
    return Sum(f"You own {n} calls with a delta of {delta:g} and a gamma of {gamma:g}. The market rises {move}. About how many units should you now be short to be hedged?", a, .5, "", f"Delta becomes {delta:g} + {gamma:g} × {move} = {delta + gamma * move:.2f}, and {n} × that is {a:.0f}.")


def draw_implied(v):
    implied, real = v["implied"], v["real"]
    edge = real - implied
    return Picture(f"The option price assumes moves of {implied / 15.87:.1f}% a day. The market's been moving {real / 15.87:.1f}%. {'Owning options and hedging them would have paid.' if edge > 0 else 'Selling options and hedging them would have paid, until the day it did not.' if edge < 0 else 'Neither side has an edge.'}",
                   bars={"Priced in, a day": implied / 15.87, "Actual, a day": real / 15.87}, y="Normal daily move", unit="%")


def now_implied(n: Now):
    if n.vix is None or n.shares is None or len(n.shares) < 30:
        return ""
    real = n.shares.pct_change().dropna().tail(21).std() * math.sqrt(Q.DAYS) * 100
    return f"The VIX is {n.vix:.1f}, so S&P options price in about {n.vix / 15.87:.1f}% a day for the next month. Over the last month it moved about {real / 15.87:.1f}% a day, a volatility of {real:.0f}%. Options usually cost a bit more than what follows, because people pay for protection."


def sum_implied(rng):
    vix = pick(rng, 12, 16, 20, 24, 32, 40)
    return Sum(f"The VIX is {vix}. Roughly what daily move in the S&P does that price in, in %?", vix / 15.87, .07, "%", f"Divide by about 16, the square root of the trading days in a year: {vix} ÷ 16 = {vix / 16:g}%.")


P, RM, SB, OV = TOPICS
LESSONS = (
    Lesson("expected-value", "Expected value", P, "Is this bet worth taking?",
           ("It's the average result if you could make the same bet over and over. Multiply each outcome by its chance, and add them up.",
            "Winning often isn't the same as making money. A trade that wins 40% of the time pays if its wins are twice the size of its losses.",
            "Costs come off every time, win or lose, so a small edge can vanish."),
           "Average = chance of winning × size of a win − chance of losing × size of a loss − costs",
           (Slider("win", "Win rate", 10, 90, 45, 1, "%"), Slider("pays", "Win size, for each 1 risked", .5, 4, 1.5, .1), Slider("cost", "Cost per bet, for each 1 risked", 0, .3, .05, .01)), draw_ev,
           Use("Play a few rounds and work out your own average: your win rate, and the size of your wins against your losses.", "You vs the rule", "views/simple.py"),
           (Choice("A rule wins 35% of the time, and its wins are three times its losses. What should you expect?", ("It makes money on average", "It loses money, because it's wrong more often than right", "It breaks even"),
                   "0.35 × 3 − 0.65 × 1 = +0.40 for every 1 risked. You'd still need the patience to be wrong two times in three."),
            Choice("You cut your winners early, so wins are now smaller. What happens to the win rate you need?", ("It goes up", "It goes down", "It stays the same"), "Smaller wins pay for fewer losses, so you have to be right more often."),
            Choice("Someone shows you a strategy with a 90% win rate. What's the first thing to ask?", ("How big the losses are", "How long it took to build", "Which market it's for"), "Nine wins of £10 and one loss of £200 is a 90% win rate and a losing strategy. Selling options often looks like this."))
           , sum_ev),
    Lesson("updating-odds", "Updating your odds", P, "A signal went off. How likely is it to be real?",
           ("Start with how often the thing happens anyway. Then adjust for the signal. Skipping the first step is the most common mistake in probability.",
            "If real setups are rare, most signals are false alarms, even from a good detector. There are just so many more chances for a false one.",
            "This is Bayes' rule. It's easiest to picture 1,000 cases and count."),
           "Chance it's real = real signals ÷ (real signals + false alarms)",
           (Slider("before", "How often it's real to start with", 1, 50, 10, 1, "%"), Slider("hit", "Real ones the signal catches", 50, 99, 80, 1, "%"), Slider("false", "False alarm rate", 1, 50, 20, 1, "%")), draw_bayes,
           Use("Before each call in the Crowd game, say how often these usually end badly. Then look at the chart and adjust.", "Crowd game", "views/judge.py"),
           (Choice("Real setups are 1 in 100. Your signal catches 90% of them and has a 10% false alarm rate. It goes off. How likely is it to be real?", ("About 8%", "About 90%", "About 50%"),
                   "In 1,000 cases it catches 9 of the 10 real ones and goes off on 99 of the other 990. 9 ÷ 108 is about 8%."),
            Choice("What helps most when real setups are rare?", ("Fewer false alarms", "Catching a few more of the real ones", "Trading more often"), "Nearly all your signals come from the big pile of cases that aren't real, so that's where the improvement is."),
            Choice("A second, independent signal also goes off. What should you do?", ("Update again, starting from the new chance", "Ignore it, because you've already updated", "Add the two hit rates together"), "Today's answer is tomorrow's starting point. It only works if the second signal really is independent, and market signals often aren't."))
           , sum_bayes),
    Lesson("skill-or-luck", "Skill or luck", P, "Is my win rate real, or have I just been lucky?",
           ("A short run tells you very little. Thirteen trades can look brilliant or awful by chance alone.",
            "The uncertainty shrinks with the square root of the number of trades. To halve it you need four times as many.",
            "So ask for a range and not a number. If the range includes what luck would give you, you don't know yet."),
           "Uncertainty ≈ √(win rate × loss rate ÷ number of trades), and the 95% range is about two of those either side",
           (Slider("n", "Trades", 5, 500, 13, 1), Slider("rate", "Win rate so far", 30, 90, 60, 1, "%")), draw_luck,
           Use("Look at your score against the rule, and put your number of trades in the slider above. Is the gap bigger than luck?", "Trading account", "views/trading.py"),
           (Choice("You've won 7 out of 10. What can you say?", ("Not much yet, because a coin does that one time in six", "You have a 70% win rate", "You're better than chance"), "A fair coin gives 7 or more heads in 10 about 17% of the time."),
            Choice("You have 100 trades and want to know your win rate twice as precisely. How many do you need in total?", ("400", "200", "141"), "Uncertainty falls with the square root, so half the uncertainty takes four times the trades."),
            Choice("Out of 1,000 traders flipping coins, how many get 10 heads in a row?", ("About 1", "None", "About 100"), "(½)¹⁰ is about 1 in 1,000. Someone always does, and it looks exactly like skill."))
           , sum_luck, needs=("expected-value",)),
    Lesson("bet-sizing", "Bet sizing", P, "How much should I risk?",
           ("A good bet can still ruin you if it's too big. Losing half your money takes a 100% gain to get back.",
            "The Kelly formula gives the size that grows a pot fastest over time. Risk more than that and you get more danger for less growth. At around double, the growth is gone.",
            "It only works if you know your edge, and you never really do. That's why most professionals use half of it or much less."),
           "Share to risk = chance of winning − chance of losing ÷ win size",
           (Slider("win", "Win rate", 20, 80, 55, 1, "%"), Slider("pays", "Win size, for each 1 risked", .5, 4, 1, .1), Slider("size", "What you'd risk each time", 0, 60, 20, 1, "%")), draw_kelly,
           Use("Your Trading account sizes each trade by how jumpy the market is. Compare that with what Kelly would say for your win rate.", "Trading account", "views/trading.py"),
           (Choice("You lose 20%, then make 20%. Where are you?", ("Down 4%", "Back where you started", "Up 4%"), "0.8 × 1.2 = 0.96. Losses hurt more than equal gains help, and the gap grows with size."),
            Choice("You think your edge is bigger than it really is. What does Kelly do?", ("Tells you to bet too much", "Tells you to bet too little", "Corrects for it"), "It trusts the numbers you give it. Betting half protects you from being wrong about them."),
            Choice("Kelly says 0%. What does that mean?", ("The bet has no edge, so don't take it", "Bet the minimum", "Wait for a bigger pot"), "No sizing rule can turn a losing bet into a winning one."))
           , sum_kelly, needs=("expected-value",)),
    Lesson("dv01", "DV01", RM, "How much do I make or lose when yields move?",
           ("DV01 is the money you gain or lose when yields move by one basis point. It's how rates desks measure risk, because £10m of a 2-year and £10m of a 30-year are completely different bets.",
            "Longer bonds have more of it, because more of the money comes back later. It grows more slowly at the long end, since far-off payments are worth less today.",
            "Prices and yields go opposite ways. If you own the bond, a rise in yields costs you."),
           "DV01 ≈ amount × duration ÷ 10,000",
           (Slider("years", "Years to maturity", 1, 30, 10, 1), Slider("rate", "Yield", .5, 10, 5, .25, "%")), draw_dv01,
           Use("Every trade on the rates desk is sized by DV01. Play a round and watch how your risk changes with each client.", "Flow simulator", "views/flow.py"),
           (Choice("You're long £5,000 of DV01 and yields fall 6bp. What happens?", ("You make about £30,000", "You lose about £30,000", "You make about £833"), "£5,000 × 6, and falling yields mean rising prices."),
            Choice("Two bonds are the same size, but one has more years left. Which has more DV01?", ("The longer one", "The shorter one", "They're the same"), "More of its money arrives later, so a change in the yield changes its value more."),
            Choice("You pay fixed on a 10-year swap. What do you want yields to do?", ("Rise", "Fall", "Stay put"), "Paying fixed locks in today's rate. If rates rise, that's a bargain. It has the same direction as being short a bond."))
           , sum_dv01, now_dv01),
    Lesson("convexity", "Convexity", RM, "Why is DV01 wrong for big moves?",
           ("DV01 treats the link between price and yield as a straight line. It's really a curve, and the difference shows up in big moves.",
            "If you own a bond, the curve helps you both ways. You lose a bit less than DV01 says when yields rise, and make a bit more when they fall.",
            "Long bonds have far more of it. That's worth paying for, which is one reason 30-year yields can sit below 20-year ones."),
           "Price change ≈ −duration × move + ½ × convexity × move²",
           (Slider("years", "Years to maturity", 2, 30, 30, 1), Slider("move", "Move in yields", -300, 300, 100, 10, "bp")), draw_convexity,
           Use("Look at the 30-year gilt's biggest days. Those are the days DV01 alone would have got wrong.", "UK 30-year", "views/rate.py", (("name", "uk-30-year"),)),
           (Choice("You own a 30-year and yields jump 100bp. How does your loss compare with what DV01 said?", ("A bit smaller", "A bit bigger", "Exactly the same"), "The curve bends in the owner's favour."),
            Choice("When does convexity matter most?", ("Big moves in long bonds", "Small moves in short bonds", "It always matters equally"), "It grows with the square of the move, and with maturity."),
            Choice("Most US mortgages can be repaid early when rates fall. What does that do for whoever owns them?", ("Gives them negative convexity", "Gives them extra convexity", "Nothing"), "They get their money back just when they'd like to keep the high rate, so they gain less when yields fall. Hedging that can push Treasury yields around."))
           , sum_convexity, needs=("dv01",)),
    Lesson("curve-trades", "Weighting a curve trade", RM, "How do I bet on 2s10s and not on rates?",
           ("A steepener buys the 2-year and sells the 10-year. You want to make money when the gap widens, whatever yields do overall.",
            "Buy and sell the same amount and it doesn't work. The 10-year has about four times the DV01, so you've mostly just sold the 10-year.",
            "Match the DV01s and a parallel move cancels out. What's left is the gap."),
           "2-year amount = 10-year amount × 10-year DV01 ÷ 2-year DV01",
           (Slider("two", "2-year yield moves", -50, 50, 20, 1, "bp"), Slider("ten", "10-year yield moves", -50, 50, 20, 1, "bp")), draw_curve,
           Use("Open UK 2s10s, and overlay the 2-year and then the 10-year. Which end usually drives it?", "UK 2s10s", "views/rate.py", (("name", "uk-2s10s"),)),
           (Choice("You have a DV01-weighted steepener and all yields rise 30bp. What do you make?", ("About nothing", "A lot", "A big loss"), "That's the point of the weighting. Only the gap matters."),
            Choice("The 2-year falls 25bp and the 10-year falls 5bp. What kind of move is it?", ("A bull steepener", "A bear steepener", "A bull flattener"), "Yields fell, so it's good for bonds, which makes it bull. The gap widened, so it's a steepener. It's typical when markets price in cuts."),
            Choice("Why do you need more money in the 2-year side?", ("Each £1m of it carries less risk", "It pays a higher yield", "It's harder to sell"), "With about a quarter of the DV01, you need about four times as much to balance the 10-year."))
           , sum_curve, now_curve, needs=("dv01",)),
    Lesson("forward-rates", "Forward rates", RM, "What is the market saying rates will be later?",
           ("You can lend for five years, or lend for two and then lend again for three. If both are fairly priced, the 3-year rate in two years' time is already decided by today's prices.",
            "That's a forward rate. It's the break-even, so a view on rates is really a view on whether they'll end up above or below the forward.",
            "It isn't a pure forecast. Lenders often want extra for tying money up, so forwards can sit above what people really expect."),
           "(1 + 5-year)⁵ = (1 + 2-year)² × (1 + forward)³",
           (Slider("two", "2-year rate", 1, 8, 4.5, .05, "%"), Slider("five", "5-year rate", 1, 8, 4.65, .05, "%")), draw_forward,
           Use("The SONIA chart is a line of forwards. Pick a date on it and decide whether you'd bet above or below.", "Rates", "views/rates.py"),
           (Choice("The 2-year yields less than the 1-year. What do forwards say about rates?", ("They're priced to fall", "They're priced to rise", "Nothing"), "The second year has to be lower than the first to bring the average down."),
            Choice("You think the Bank will cut, and so does everyone else. Can you make money from it?", ("Only if it cuts more or sooner than the forwards say", "Yes, by receiving fixed", "Yes, by buying any gilt"), "Expected cuts are already in the price. You're paid for disagreeing with the forward and being right."),
            Choice("Forwards are 50bp above what economists expect. What's one good explanation?", ("Lenders want extra for the risk of tying money up", "Economists are always wrong", "The Bank sets forwards too high"), "That's the term premium. It means a forward isn't the same as a forecast."))
           , sum_forward, now_forward, needs=("dv01",)),
    Lesson("signal-and-noise", "Signal and noise", SB, "Is this a move or just wobble?",
           ("Prices are a signal plus noise, just like a measurement in the lab. A moving average is a low-pass filter: it lets slow changes through and blocks fast ones.",
            "Averaging more days leaves less noise. But the filter has a delay, so you find out about a turn later. You can't get rid of both.",
            "Markets make it worse than in the lab. The signal is tiny next to the noise, and it changes once other people find it."),
           "Noise left ≈ 1 ÷ √days, and delay ≈ (days − 1) ÷ 2",
           (Slider("window", "Days averaged", 1, 100, 20, 1), Slider("noise", "Noise", .2, 4, 1.5, .1)), draw_noise,
           Use("Your first experiment was exactly this on 10-year gilts. See what the filter bought you, and what the delay cost.", "Trend algo", "views/trend.py"),
           (Choice("You go from a 10-day to a 40-day average. What happens to the noise?", ("It halves", "It falls by three quarters", "It disappears"), "Four times the days, and √4 is 2."),
            Choice("What's the price of a smoother line?", ("You see turns later", "You trade more", "You lose the trend"), "A 40-day average is about 20 days behind."),
            Choice("Why is this harder in markets than with a sensor?", ("The signal is small and changes when people trade on it", "Prices can't be averaged", "There isn't enough data on any market"), "A radio signal doesn't stop because you've tuned in. A trading signal can."))
           , sum_noise),
    Lesson("correlation-and-beta", "Correlation and beta", SB, "How much of this is really the same bet?",
           ("Correlation says how closely two things move together, from −1 to +1. Beta says how much one moves when the other does. Beta is the one you hedge with.",
            "Hedges disappoint more than people expect. With a correlation of 0.6, the best possible hedge still leaves 80% of your risk.",
            "Use daily moves and not price levels. Two lines that both drift up look related even when they aren't. Correlations also tend to jump in a panic, just when you need the hedge."),
           "Beta = correlation × your volatility ÷ the hedge's. Risk left = √(1 − correlation²)",
           (Slider("link", "Correlation", -1, 1, .6, .05), Slider("ratio", "Your volatility ÷ the hedge's", .5, 3, 1.5, .1)), draw_beta,
           Use("Put gold and the US real yield on one chart. The lines look like mirror images, so check the daily number underneath.", "Compare", "views/compare.py", (("lines", "gold,us-real-yield"),)),
           (Choice("A hedge has a correlation of 0.5 with your position. How much risk can it remove at best?", ("About 13%", "50%", "75%"), "√(1 − 0.25) is 0.87, so 87% of the risk is still there."),
            Choice("Two shares both doubled over three years. What does that say about their correlation?", ("Nothing on its own", "It's close to 1", "It's above 0.5"), "They could have gone up on completely different days. Look at daily moves."),
            Choice("You own four positions that all fall when the dollar rises. How many bets do you have?", ("Closer to one", "Four", "Two"), "If they share the same driver, they'll lose together."))
           , sum_beta, now_beta),
    Lesson("sharpe-ratio", "Sharpe ratio", SB, "Is this strategy any good, or just risky?",
           ("It's the return above cash, divided by how much the returns jump about. It lets you compare a quiet strategy with a wild one.",
            "For one strategy over many years, 0.5 is decent and 1 is very good. If a backtest shows 3, the first thing to suspect is the backtest.",
            "Even a real edge has losing years. A Sharpe of 0.5 loses money about three years in ten, so you need to know that before you start and not find out halfway."),
           "Sharpe = (yearly return − cash) ÷ yearly volatility",
           (Slider("sharpe", "Sharpe ratio", 0, 3, .7, .1), Slider("vol", "Volatility", 5, 30, 10, 1, "%")), draw_sharpe,
           Use("Go back over your finished experiments. Which ones had an edge too small to tell from luck?", "Finished experiments", "views/finished.py"),
           (Choice("A makes 20% with 40% volatility. B makes 8% with 8%. Cash pays 4%. Which has the better Sharpe?", ("B, at 0.5 against 0.4", "A, because it makes more", "They're equal"), "(20 − 4) ÷ 40 = 0.4 and (8 − 4) ÷ 8 = 0.5. You could scale B up to make more than A for the same risk."),
            Choice("What does Sharpe miss?", ("Rare, huge losses", "How much it made", "How jumpy it was"), "Selling insurance has a lovely Sharpe until the day it pays out."),
            Choice("A strategy with a true Sharpe of 0.7 loses money this year. What should you think?", ("That happens about one year in four", "It's broken", "The backtest was wrong"), "One year says very little. Decide before you start what would make you stop."))
           , sum_sharpe, needs=("skill-or-luck",)),
    Lesson("overfitting", "Overfitting", SB, "Why do great backtests fail?",
           ("Try enough rules and one will look brilliant by luck. The more you try, the better the best one looks, even if none of them work.",
            "It counts every version, including the ones you changed after seeing the result. Moving a slider until the line goes up is trying lots of rules.",
            "The defence is to keep some data locked away, decide the rule first, and then look once. It's also why your lab keeps a final test period."),
           "Best by luck ≈ highest of that many random draws ÷ √years of data",
           (Slider("tries", "Rules tried", 1, 500, 50, 1), Slider("years", "Years of data", 1, 20, 5, 1)), draw_overfit,
           Use("Change something in the Algo lab and count how many versions you try. Then come back and see what luck alone would give you.", "Algo lab", "views/lab.py"),
           (Choice("You test 20 useless rules at the 5% level. How many do you expect to pass?", ("About one", "None", "About five"), "20 × 5% = 1. That one's probably the one you'd have shown everyone."),
            Choice("You look at the final test, change one setting and run it again. What's wrong?", ("It isn't an unseen test any more", "Nothing, if it was a small change", "The result will always get worse"), "Once you've changed something because of it, it's part of the data you fitted to."),
            Choice("Which result would you trust more?", ("One simple rule that works in eight markets", "A rule with 12 settings that works in one", "The best of 300 versions"), "Fewer choices and more places to fail make luck a worse explanation."))
           , sum_overfit, needs=("sharpe-ratio",)),
    Lesson("volatility", "Volatility and time", OV, "How far could this move?",
           ("Volatility is the size of a normal move. It doesn't say which way.",
            "It grows with the square root of time and not with time itself, because up days and down days partly cancel. Four times as long is only twice as far.",
            "That gives you the rule of 16: there are about 252 trading days in a year, and √252 is close to 16. A yearly figure divided by 16 is a daily one."),
           "Move over n days = daily move × √n",
           (Slider("daily", "Normal daily move", .2, 5, 1, .1, "%"), Slider("days", "Trading days", 1, 250, 20, 1)), draw_vol,
           Use("Open the market you trade most. Its page shows a normal day, and how the volatility has changed.", "Your market", "views/market.py", (("name", "{market}"),)),
           (Choice("A share has 32% yearly volatility. What's a normal day?", ("About 2%", "About 0.1%", "About 5%"), "32 ÷ 16 = 2."),
            Choice("A normal day is 1%. How often does a move of more than 1% happen, roughly?", ("About one day in three", "About one day in twenty", "Hardly ever"), "About two thirds of days fall inside one standard deviation. Markets also have more huge days than the bell curve says."),
            Choice("You want a stop that noise alone rarely hits within 16 days. A normal day is 1%. Which is most sensible?", ("About 8% away", "About 2% away", "About 4% away"), "A normal 16-day move is 1 × √16 = 4%, so a 4% stop gets hit by noise all the time. Two of those gives it room."))
           , sum_vol, now_vol),
    Lesson("option-prices", "What an option is worth", OV, "Why pay for something that might expire worthless?",
           ("A call gives you the right to buy at a set price, the strike. If the market ends above it, you collect the difference. If not, you lose only what you paid.",
            "You're paying for the chance of a big move, so an option is worth more with more time or more volatility. Direction matters less than people think.",
            "A put is the same thing on the way down. Own both at the same strike and you have a straddle, which pays if the market moves a lot either way."),
           "Price = what it would pay today + extra for time and volatility",
           (Slider("vol", "Volatility", 5, 80, 20, 1, "%"), Slider("days", "Days left", 1, 365, 90, 1), Slider("strike", "Strike", 80, 120, 100, 1)), draw_option,
           Use("The VIX is the price of S&P options, as a volatility. See what it costs now against the past year.", "VIX", "views/market.py", (("name", "vix"),)),
           (Choice("Volatility doubles and the price doesn't move. What happens to a 100 call when the market's at 100?", ("It's worth about twice as much", "Nothing", "It's worth a bit less"), "For a strike near the market, the price is roughly in line with volatility."),
            Choice("You buy a straddle before a Budget for 3. The market moves 2. What happens if you hold to the end?", ("You lose 1", "You make 2", "You lose 3"), "It pays 2 and cost 3. You need a move bigger than the price, not just a move."),
            Choice("Who can lose more than they put in?", ("The person who sold the call", "The person who bought the call", "Neither"), "The buyer's loss stops at the price paid. The seller of a call has no limit."))
           , sum_option, needs=("volatility",)),
    Lesson("greeks", "Delta, gamma and theta", OV, "How do traders hedge options?",
           ("Delta is how much the option moves when the market moves by 1. It's also how much of the market you'd trade to hedge it.",
            "Gamma is how fast delta changes. If you own options, you sell after rises and buy after falls, and make a little each time. If you've sold them, you're forced to do the opposite.",
            "Theta is what it costs to wait. Owning gamma isn't free: you pay for it in time value every day. Near expiry and near the strike, both get extreme."),
           "New delta ≈ old delta + gamma × move",
           (Slider("spot", "Market price", 80, 120, 100, 1), Slider("days", "Days left", 2, 180, 30, 1), Slider("vol", "Volatility", 5, 60, 20, 1, "%")), draw_greeks,
           Use("There isn't an options desk in the app yet, so use it in words. Try the interview questions on gamma.", "Interview questions", "views/test.py", (("part", "interview"),)),
           (Choice("You've sold calls and hedged them. The market jumps. What do you have to do?", ("Buy more of the market, at the higher price", "Sell some of the market", "Nothing, you're hedged"), "Delta went up, so you're short again. Buying high and selling low is what being short gamma costs you."),
            Choice("When is gamma largest?", ("Near the strike, just before expiry", "Far from the strike", "With a year to go"), "Delta has to jump from 0 to 1 around the strike, and there's hardly any time left to do it."),
            Choice("Every dealer is short gamma and the market starts falling. What happens?", ("Their hedging makes the fall worse", "Their hedging slows the fall", "It makes no difference"), "They all have to sell as it falls. When dealers own gamma, they calm the market instead."))
           , sum_greeks, needs=("option-prices",)),
    Lesson("implied-and-realised", "Implied against realised", OV, "Are options cheap or expensive?",
           ("An option's price has a volatility baked into it. That's implied volatility. What the market then does is realised volatility.",
            "Buy an option and keep hedging it, and you end up with a bet on the difference. You make money if the market moves more than the price assumed.",
            "Implied is usually a bit higher, because people pay extra for protection. Selling it earns a little most of the time, and now and then loses a lot."),
           "Daily move priced in ≈ implied volatility ÷ 16",
           (Slider("implied", "Implied volatility", 5, 60, 20, 1, "%"), Slider("real", "Realised volatility", 5, 60, 15, 1, "%")), draw_implied,
           Use("Put the VIX and the S&P on one chart. Look for stretches where the VIX stayed high and the market hardly moved.", "Compare", "views/compare.py", (("lines", "vix,s-and-p-500"),)),
           (Choice("Implied is 24% and you expect moves of about 1% a day. What would you rather do?", ("Sell the option and hedge it", "Buy the option and hedge it", "Nothing, it's fair"), "24 ÷ 16 is 1.5% a day, and you expect 1%. Just remember what happens if you're wrong."),
            Choice("Why is implied usually above realised?", ("People pay extra for protection", "Traders can't do the sums", "Realised is measured wrong"), "It works like insurance, which also costs more than it pays out on average."),
            Choice("The VIX jumps before the Fed and drops straight after, though the market barely moved. Why?", ("The uncertainty it was pricing has gone", "Traders made a mistake", "The Fed sells options"), "The option was paying for one big unknown day. Once it's passed, that day drops out of the price."))
           , sum_implied, now_implied, needs=("option-prices",)),
)
BY_SLUG = {x.slug: x for x in LESSONS}
BY_NAME = {x.name: x for x in LESSONS}
