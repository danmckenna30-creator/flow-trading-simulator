import streamlit as st

from terminal import feeds, live, signals, ui
from terminal.config import COMMODITIES

st.title("Commodities")
prices, source = live.prices()
names = [c for c in COMMODITIES if c in prices]
if not names:
    st.error("Commodity prices aren't loading from Yahoo Finance. Try again in a few minutes.")
    st.stop()
snap = feeds.snapshot(prices[names])
top = snap["z"].abs().idxmax()
quarter = prices[names].dropna().tail(63)
perf = (quarter.iloc[-1] / quarter.iloc[0] - 1) * 100
ui.read(f"The most unusual move is {top.lower()}, <b>{snap.loc[top, 'change']:+.1f}%</b>, about <b>{abs(snap.loc[top, 'z']):.1f}</b> "
        f"times a normal day. Over three months, {perf.idxmax().lower()} has done best at <b>{perf.max():+.0f}%</b> "
        f"and {perf.idxmin().lower()} worst at <b>{perf.min():+.0f}%</b>.")
ui.market_table(prices, snap, names, "comm")

st.header("Performance")
a, b = st.columns([3, 1])
picked = a.multiselect("Compare", names, default=[n for n in ("Brent crude", "Gold", "Copper") if n in names], max_selections=5)
span = b.selectbox("Period", ["1 month", "3 months", "6 months", "1 year", "2 years"], index=2)
days = {"1 month": 21, "3 months": 63, "6 months": 126, "1 year": 252, "2 years": 520}[span]
if picked:
    window = prices[picked].dropna().tail(days)
    ui.chart(ui.lines(window / window.iloc[0] * 100, fmt=".1f"), 360, key="perf")
    st.caption("Start of the period = 100, so you can compare percentage moves. These are front-month futures, which can "
               "jump when the contract rolls.")

left, right = st.columns([3, 2], gap="large")
with left:
    st.header("What moves together")
    ui.correlation(signals.return_correlation(prices[names], 60), "comm_corr")
    st.caption("Daily returns, last 60 trading days. The further from zero, the better one hedges the other, as with Brent and WTI.")
with right:
    st.header("How jumpy each one is")
    vol = prices[names].pct_change(fill_method=None).tail(60).std() * 252 ** 0.5 * 100
    ui.bars(vol, fmt=".0f", suffix="%", key="vol")
    st.caption("Annualised volatility over 60 days. For the same risk, halve the position when volatility doubles.")

facts = "\n".join(f"{n}: {r['change']:+.2f}% today, {r['z']:+.1f} times normal, {perf[n]:+.1f}% in three months, "
                  f"{vol[n]:.0f}% volatility" for n, r in snap.iterrows())
ui.commentary("Write a commodity note", f"""You are a commodity strategist. In under 130 words of plain prose, say what stands
out across energy, metals and agriculture and what it might mean for a macro desk. Use only these figures. You have no
news, so describe the moves without inventing reasons:
{facts}""", "comm_note")
ui.chat(facts, "commodities")
