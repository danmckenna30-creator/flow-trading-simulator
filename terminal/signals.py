"""Turning data into readings. Plain Python, no Streamlit."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

# ── Risk score ─────────────────────────────────────────────────────────────

RISK_WEIGHTS = {"S&P 500": 0.30, "VIX": -0.20, "Copper": 0.20, "USD/JPY": 0.15, "Brent crude": 0.15}


def risk_score(snap: pd.DataFrame) -> tuple[float, pd.Series]:
    """Is today a risk-on day? Weighted average of how unusual each move is.

    Moves are in standard deviations, so a 1% day in copper and a 1% day in the
    S&P are not treated as equal. VIX counts negatively. Missing markets drop out
    and the remaining weights are scaled back up to one.
    """
    z = {n: snap.loc[n, "z"] for n in RISK_WEIGHTS if n in snap.index and pd.notna(snap.loc[n, "z"])}
    total = sum(abs(RISK_WEIGHTS[n]) for n in z)
    if not total:
        return np.nan, pd.Series(dtype=float)
    parts = pd.Series({n: RISK_WEIGHTS[n] * np.clip(v, -4, 4) / total for n, v in z.items()})
    return float(parts.sum()), parts


def risk_label(score: float) -> str:
    if pd.isna(score):
        return "No data"
    return "Risk-on" if score > 0.4 else "Risk-off" if score < -0.4 else "Neutral"


# ── Yield curve ────────────────────────────────────────────────────────────

def curve_shape(slope: float) -> str:
    """Name the 2s10s slope, in percentage points."""
    if slope < 0:
        return "Inverted"
    return "Flat" if slope < 0.25 else "Normal" if slope < 1.0 else "Steep"


def curve_move(curve: pd.DataFrame, days: int = 20) -> str:
    """What the curve did over a period, in trader's words."""
    if len(curve) <= days:
        return ""
    d2, d10 = ((curve[t].iloc[-1] - curve[t].iloc[-1 - days]) * 100 for t in ("2Y", "10Y"))
    slope = d10 - d2
    if abs(slope) < 3:  # the whole curve moved together, or not at all
        level = (d2 + d10) / 2
        return "Little change" if abs(level) < 5 else f"Parallel move {'up' if level > 0 else 'down'} of {abs(level):.0f}bp"
    # Bull means yields fell on average, bear means they rose.
    direction = "Bull" if (d2 + d10) < 0 else "Bear"
    return f"{direction} {'steepening' if slope > 0 else 'flattening'}"


def spread_bp(first: pd.Series, second: pd.Series) -> pd.Series:
    """first minus second in bp, only on days both were published. The Bank of
    England runs a few days behind the Fed, so the latest values don't match up."""
    return ((first - second) * 100).dropna()


# ── Headlines ──────────────────────────────────────────────────────────────

THEMES = {
    "oil_supply": ["opec", "opec+", "production cut", "supply cut", "oil output"],
    "oil_geopolitics": ["middle east", "iran", "israel", "houthi", "red sea", "sanctions", "missile", "ceasefire"],
    "oil_demand": ["oil demand", "jet fuel", "fuel demand", "air travel"],
    "energy_prices": ["energy prices", "energy bills", "gas prices", "power prices", "ofgem"],
    "china_growth": ["china", "chinese", "beijing", "pboc"],
    "manufacturing": ["pmi", "manufacturing", "factory", "factories"],
    "inflation": ["inflation", "cpi", "ppi", "yields", "interest rate", "interest rates", "fed", "federal reserve",
                  "boe", "bank of england", "ecb", "rate cut", "rate hike", "rate cuts", "rate hikes"],
    "weather": ["drought", "harvest", "crop", "crops", "heatwave", "flood", "floods"],
    "grain_supply": ["grain", "wheat", "corn", "export ban"],
    "ai_hype": ["ai", "artificial intelligence", "chip", "chips", "semiconductor", "semiconductors", "gpu", "nvidia",
                "openai", "anthropic"],
}
RELEVANT = ["inflation", "rates", "fed", "federal reserve", "fomc", "earnings", "growth", "recession", "jobs", "cpi",
            "gdp", "yields", "treasury", "treasuries", "payrolls", "retail sales", "bank of england", "boe", "gilt",
            "gilts", "ftse", "sterling", "pound", "ecb", "eurozone", "bund", "dax", "oil", "opec", "gold", "copper",
            "sanctions", "tariff", "tariffs", "stocks", "bonds", "dollar", "central bank", "unemployment"]
# These also turn up in names and everyday stories, such as Sterling, Illinois. Alone they
# don't make a headline relevant. They need another relevant word, or a word about a move beside them.
AMBIGUOUS = ["sterling", "pound", "jobs", "growth", "rates", "copper"]
MOVES = ["rise", "rises", "rose", "fall", "falls", "fell", "slip", "slips", "jump", "jumps", "climb", "climbs", "drop",
         "drops", "gain", "gains", "slide", "slides", "rally", "rallies", "low", "high", "market", "markets", "traders",
         "investors", "price", "prices", "economy", "forecast", "forecasts", "euro", "currency"]
TOPICS = [
    ("inflation", ["inflation", "cpi", "ppi", "rpi"]),
    ("policy", ["fed", "fomc", "ecb", "bank of england", "boe", "interest rate", "interest rates", "rate cut",
                "rate cuts", "rate hike", "rate hikes", "central bank"]),
    ("geopolitics", ["war", "conflict", "sanctions", "ukraine", "middle east", "nato", "tariff", "tariffs"]),
    ("energy", ["oil", "energy", "gas", "opec", "brent", "wti"]),
    ("earnings", ["earnings", "profit", "profits", "revenue", "results", "outlook"]),
    ("uk", ["uk", "ftse", "sterling", "pound", "gilt", "gilts", "chancellor", "budget"]),
    ("europe", ["euro", "eurozone", "bund", "dax", "german", "germany", "france"]),
    ("growth", ["china", "pmi", "manufacturing", "trade", "gdp"]),
]


def mentions(text: str, words: list[str]) -> int:
    """How many of these words or phrases appear, as whole words.

    Version 1 looked for letters anywhere, so "ai" matched "said" and "rain".
    """
    text = str(text).lower()
    return sum(bool(re.search(rf"(?<![\w]){re.escape(w)}(?![\w])", text)) for w in words)


def relevance(headline: str) -> int:
    """How many market words a headline has. Zero means it isn't shown."""
    count = mentions(headline, RELEVANT)
    if count != 1 or not mentions(headline, AMBIGUOUS):
        return count
    # "Sterling falls" is about the pound. "Sterling, Rock Falls" is about two towns.
    parts = re.split(r"[,;:]", str(headline))
    return int(any(mentions(part, AMBIGUOUS) and mentions(part, MOVES) for part in parts))


def topic(headline: str) -> str:
    return next((name for name, words in TOPICS if mentions(headline, words)), "other")


def themes(headlines: list[str]) -> dict[str, list[str]]:
    """Active themes, each with the headlines that triggered it."""
    found = {name: [h for h in headlines if mentions(h, words)] for name, words in THEMES.items()}
    return {name: hits for name, hits in found.items() if hits}


# ── Correlation ────────────────────────────────────────────────────────────

def return_correlation(prices: pd.DataFrame, days: int = 60) -> pd.DataFrame:
    """Correlation of daily returns, on days every market traded.

    Correlating price levels, as version 1 did, finds links between any two
    things that happen to be trending.
    """
    return prices.dropna().pct_change().dropna().tail(days).corr()
