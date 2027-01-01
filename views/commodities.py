import streamlit as st

from terminal import live, signals, ui
from terminal.config import COMMODITIES

prices, source = live.prices()
names = [c for c in COMMODITIES if c in prices]
if not names:
    ui.page("Commodities")
    st.error("Commodity prices aren't loading from Yahoo Finance. Try again in a few minutes.")
    st.stop()
snap = live.snapshot(prices[names])
sure = snap if snap["unsure"].all() else snap[~snap["unsure"]]
top = sure["z"].abs().idxmax()
quarter = prices[names].dropna().tail(63)
perf = (quarter.iloc[-1] / quarter.iloc[0] - 1) * 100
ui.page("Commodities", f"{snap['date'].max():%d %B %Y}")
ui.read(f"The most unusual move is {top.lower()}, {snap.loc[top, 'change']:+.1f}%, about {abs(snap.loc[top, 'z']):.1f} times a normal "
        f"day. Over three months {perf.idxmax().lower()} has done best ({perf.max():+.0f}%) and {perf.idxmin().lower()} worst "
        f"({perf.min():+.0f}%).")
left, right = st.columns([11, 9], gap="large")
with left:
    ui.market_table(prices, snap, COMMODITIES, {n: source[n] for n in names})
with right:
    ui.section("Volatility", "Annualised, last 60 trading days")
    vol = prices[names].pct_change(fill_method=None).tail(60).std() * 252 ** 0.5 * 100
    ui.tap_bars(vol, fmt=".0f", suffix="%", key="vol")
    ui.source("For the same risk, halve the position when volatility doubles.")

ui.section("Performance", "Start of the period = 100")
a, b = st.columns([3, 1])
picked = a.multiselect("Compare", names, default=[n for n in ("Brent crude", "Gold", "Copper") if n in names], max_selections=5)
span = b.selectbox("Period", ["1 month", "3 months", "6 months", "1 year", "2 years"], index=2)
days = {"1 month": 21, "3 months": 63, "6 months": 126, "1 year": 252, "2 years": 520}[span]
if picked:
    window = prices[picked].dropna().tail(days)
    ui.chart(ui.lines(window / window.iloc[0] * 100, fmt=".1f"), 320, key="perf")
    ui.source("Front-month futures, which can jump when the contract rolls.")

ui.section("What moves together", "Correlation of daily returns, last 60 trading days")
table = signals.return_correlation(prices[names], 60)
ui.correlation(table, "comm_corr")
ui.strongest(table, "comm_pairs")
