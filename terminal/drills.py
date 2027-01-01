"""Timed maths: quick arithmetic, probability and market sums, made fresh each time. Plain Python, no Streamlit."""
from __future__ import annotations

from math import comb

import numpy as np

from .lessons import LESSONS, Sum, pick

KINDS = {"Arithmetic": 20, "Probability": 90, "Market maths": 90}         # seconds a question, unless you change it


def arithmetic(rng) -> Sum:
    kind = int(rng.integers(6))
    a, b = int(rng.integers(12, 100)), int(rng.integers(3, 13))
    if kind == 0:
        c = int(rng.integers(12, 100))
        return Sum(f"{a} + {c}", a + c, 0, "", f"{a + c}.")
    if kind == 1:
        c = int(rng.integers(12, 100))
        return Sum(f"{a + c} − {c}", a, 0, "", f"{a}.")
    if kind == 2:
        return Sum(f"{a} × {b}", a * b, 0, "", f"{a // 10 * 10} × {b} = {a // 10 * 10 * b}, plus {a % 10} × {b} = {a % 10 * b}. That's {a * b}.")
    if kind == 3:
        return Sum(f"{a * b} ÷ {b}", a, 0, "", f"{a}, because {a} × {b} = {a * b}.")
    if kind == 4:
        p, n = pick(rng, 5, 15, 20, 25, 30, 35, 75), int(rng.integers(2, 40)) * 20
        return Sum(f"{p}% of {n}", p * n / 100, 0, "", f"10% is {n / 10:g}, so {p}% is {p * n / 100:g}.")
    x, bp = int(rng.integers(2, 20)) * 5, pick(rng, 5, 10, 20, 25, 50)
    return Sum(f"{bp}bp of £{x}m, in £", x * bp * 100, 0, "£", f"1bp of £1m is £100, so it's {x} × {bp} × 100 = £{x * bp * 100:,}.")


def probability(rng) -> Sum:
    kind = int(rng.integers(8))
    if kind == 0:
        n, k = pick(rng, (3, 2), (4, 2), (5, 3), (5, 2), (6, 3), (4, 3))
        a = comb(n, k) / 2 ** n
        return Sum(f"You flip a fair coin {n} times. What's the chance of exactly {k} heads, in %?", a * 100, .6, "%", f"{comb(n, k)} ways out of {2 ** n}, so {comb(n, k)}/{2 ** n} = {a * 100:.1f}%.")
    if kind == 1:
        t = int(rng.integers(3, 12))
        ways = 6 - abs(t - 7)
        return Sum(f"You roll two dice. What's the chance they add up to {t}, in %?", ways / 36 * 100, .6, "%", f"{ways} of the 36 ways make {t}, so {ways}/36 = {ways / 36 * 100:.1f}%.")
    if kind == 2:
        n = pick(rng, 2, 3, 4)
        a = 1 - (5 / 6) ** n
        return Sum(f"You roll a die {n} times. What's the chance of at least one six, in %?", a * 100, .6, "%", f"No six has chance (5/6)^{n} = {(5 / 6) ** n:.3f}. Take that from 1: {a * 100:.1f}%.")
    if kind == 3:
        r, b = int(rng.integers(3, 7)), int(rng.integers(3, 7))
        a = r * (r - 1) / ((r + b) * (r + b - 1))
        return Sum(f"A bag has {r} red and {b} blue balls. You take two without putting any back. What's the chance both are red, in %?", a * 100, .6, "%", f"{r}/{r + b} × {r - 1}/{r + b - 1} = {a * 100:.1f}%.")
    if kind == 4:
        win, lose = pick(rng, 10, 15, 20, 30), pick(rng, 1, 2, 3)
        a = win / 6 - lose * 5 / 6
        return Sum(f"You win £{win} if a die shows a six and lose £{lose} if it doesn't. What's the average result per roll, in pounds?", a, .02, "£", f"{win} × 1/6 − {lose} × 5/6 = {a:.2f}.")
    if kind == 5:
        p = pick(rng, 2, 3, 4, 5, 6, 10)
        return Sum(f"Something happens with chance 1/{p} on each try. How many tries does it take on average?", p, .01, "", f"It's 1 ÷ the chance, which is {p}.")
    if kind == 6:
        return Sum("You roll a die and can roll once more if you don't like it. Playing it right, what's your average score?", 4.25, .01, "", "Keep 4, 5 or 6, which average 5. Otherwise roll again for 3.5. Half of each: (5 + 3.5) ÷ 2 = 4.25.")
    a, b = pick(rng, 50, 60, 70, 80), pick(rng, 50, 60, 70)
    return Sum(f"Two independent trades win {a}% and {b}% of the time. What's the chance at least one wins, in %?", 100 - (100 - a) * (100 - b) / 100, .2, "%", f"Both lose {(100 - a) * (100 - b) / 100:g}% of the time, so at least one wins {100 - (100 - a) * (100 - b) / 100:g}%.")


def market(rng) -> Sum:
    return LESSONS[int(rng.integers(len(LESSONS)))].sum(rng)


MAKERS = {"Arithmetic": arithmetic, "Probability": probability, "Market maths": market}


def a_set(kind: str, n: int, seed: int) -> list[Sum]:
    """n different questions. The same seed gives the same set."""
    rng, out = np.random.default_rng(seed), []
    for _ in range(n * 30):
        q = MAKERS[kind](rng)
        if all(q.ask != x.ask for x in out):
            out.append(q)
        if len(out) == n:
            break
    return out
