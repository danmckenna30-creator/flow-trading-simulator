"""The sums behind the lessons. Plain Python, no Streamlit. Chances and rates are fractions here, so 5% is 0.05."""
from __future__ import annotations

import math

import numpy as np

DAYS = 252                                                       # trading days in a year


def normal(x):
    """The chance a standard normal number comes out below x."""
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bell(x):
    return math.exp(-x * x / 2) / math.sqrt(2 * math.pi)


# ── Bets ──

def expected(win: float, pays: float, cost: float = 0) -> float:
    """The average result of a bet that risks 1 to make `pays`."""
    return win * pays - (1 - win) - cost


def break_even(pays: float, cost: float = 0) -> float:
    return (1 + cost) / (1 + pays)


def updated(before: float, hit: float, false_alarm: float) -> float:
    """Bayes: the chance it's real once the signal has gone off."""
    return before * hit / (before * hit + (1 - before) * false_alarm)


def likely_range(wins: float, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson's 95% range for the true win rate, which still works for a handful of trades."""
    mid = (wins + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(wins * (1 - wins) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return mid - half, mid + half


def kelly(win: float, pays: float) -> float:
    return max(win - (1 - win) / pays, 0.0)


def growth(size, win: float, pays: float):
    """Average growth per bet, on a log scale, when this share of the pot is risked each time."""
    return win * np.log1p(pays * np.asarray(size)) + (1 - win) * np.log1p(-np.asarray(size))


# ── Bonds ──

def price(coupon: float, rate: float, years: float) -> float:
    """A bond paying its coupon twice a year, per 100."""
    n = round(years * 2)
    if abs(rate) < 1e-12:
        return 100 * (1 + coupon / 2 * n)
    off = (1 + rate / 2) ** -n
    return 100 * (coupon / rate * (1 - off) + off)


def duration(rate: float, years: float) -> float:
    """Modified duration of a bond priced at 100."""
    return (1 - (1 + rate / 2) ** (-2 * years)) / rate


def dv01(amount: float, rate: float, years: float) -> float:
    """What one basis point is worth on a bond priced at 100."""
    return amount * duration(rate, years) / 10_000


def forward(near: float, near_years: float, far: float, far_years: float) -> float:
    """The rate between two dates that makes the long investment match the short one rolled over. Yearly compounding."""
    return ((1 + far) ** far_years / (1 + near) ** near_years) ** (1 / (far_years - near_years)) - 1


# ── Signals ──

def best_of(tries: int) -> float:
    """The average of the highest of this many standard normal draws."""
    x = np.linspace(-8, 8, 4001)
    below = np.array([normal(v) for v in x])
    return float(np.trapezoid(x * np.gradient(below ** tries, x), x))


def smoothed(values: np.ndarray, window: int) -> np.ndarray:
    """A moving average that only looks back."""
    total = np.cumsum(np.insert(values, 0, 0.0))
    return np.array([(total[k + 1] - total[max(k + 1 - window, 0)]) / min(k + 1, window) for k in range(len(values))])


# ── Options, with interest rates at zero to keep it simple ──

def call(spot: float, strike: float, vol: float, years: float) -> dict:
    """Black-Scholes: price, delta, gamma for a move of 1, and theta for one calendar day."""
    if years <= 0 or vol <= 0:
        return {"price": max(spot - strike, 0.0), "delta": float(spot > strike), "gamma": 0.0, "theta": 0.0}
    spread = vol * math.sqrt(years)
    d1 = math.log(spot / strike) / spread + spread / 2
    return {"price": spot * normal(d1) - strike * normal(d1 - spread), "delta": normal(d1), "gamma": bell(d1) / (spot * spread), "theta": -spot * bell(d1) * vol / (2 * math.sqrt(years)) / 365}


def put(spot: float, strike: float, vol: float, years: float) -> float:
    return call(spot, strike, vol, years)["price"] - spot + strike
