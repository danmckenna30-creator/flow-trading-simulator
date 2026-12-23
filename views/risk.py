import json

import pandas as pd
import streamlit as st

from terminal import feeds, live, signals, store, ui

st.title("Risk")
prices, _ = live.prices()
snap = feeds.snapshot(prices)
score, parts = signals.risk_score(snap)
if snap.empty or pd.isna(score):
    st.error("Prices aren't loading from Yahoo Finance or FRED. Try again in a few minutes.")
    st.stop()

label = signals.risk_label(score)
vix = snap.loc["VIX", "last"] if "VIX" in snap.index else None
history = prices["VIX"].dropna() if "VIX" in prices else pd.Series(dtype=float)
driver = parts.abs().idxmax()
ui.read(f"The risk score is <b>{score:+.2f}</b>, which reads as {label.lower()}. The biggest driver is {driver}, "
        f"{'pulling it down' if parts[driver] < 0 else 'pushing it up'}."
        + (f" VIX is at <b>{vix:.1f}</b>, higher than <b>{(history < vix).mean():.0%}</b> of days in the last two years."
           if vix else ""))

left, right = st.columns(2, gap="large")
with left:
    st.header("What is driving the score")
    ui.bars(parts, key="drivers")
    st.caption("Each market's move is measured against its own normal day, then weighted: S&P 500 30%, VIX 20% (counted in "
               "reverse), copper 20%, USD/JPY 15%, Brent 15%. Above +0.4 reads as risk-on, below -0.4 as risk-off. "
               "The weights are a judgement, not an estimate.")
with right:
    st.header("VIX, two years")
    fig = ui.lines(history.to_frame("VIX"), fmt=".1f")
    ui.chart(fig, 260, legend=False, key="vix")

st.header("What moves together")
frame = pd.concat([prices[[c for c in ("S&P 500", "FTSE 100", "VIX", "GBP/USD", "USD/JPY", "Brent crude", "Gold", "Copper")
                           if c in prices]]], axis=1)
days = st.segmented_control("Trading days", [30, 60, 120, 250], default=60, key="corr_days") or 60
ui.correlation(signals.return_correlation(frame, days), "risk_corr")
st.caption("Correlation of daily returns. The further from zero, the better one hedges the other. Relationships that "
           "held in calm markets can break in a crisis. London closes before New York, so the FTSE's figures read a little low.")

st.header("Themes in the headlines")
news = store.load_news()
active = signals.themes(news["headline"].tolist()) if not news.empty else {}
details = json.loads((feeds.DATA / "themes.json").read_text(encoding="utf-8"))
if not active:
    st.info("No risk themes in the last 24 hours of headlines.")
for name, hits in active.items():
    d = details[name]
    hits = list(dict.fromkeys(hits))
    with st.expander(f"{d['label']} ({len(hits)} headline{'s' if len(hits) > 1 else ''})"):
        for h in hits[:3]:
            st.markdown("- " + h.replace("$", "\\$"))
        for title, field in (("Background", "what"), ("What a desk watches", "navigate"), ("How traders express it", "opportunity")):
            st.markdown(f"**{title}.** " + d[field].replace("$", "\\$"))
if active:
    st.caption("The headlines are live. The background is general teaching text about each theme, not a comment on today "
               "and not a recommendation.")

facts = f"Risk score {score:+.2f} ({label}). Contributions: {parts.round(2).to_dict()}.\n" + "\n".join(
    f"{n}: {r['change']:+.2f}%, {r['z']:+.1f} times a normal day" for n, r in snap.iterrows()) + f"\nThemes: {list(active)}"
ui.commentary("Write a risk summary", f"""You are a risk manager. In under 120 words of plain prose, say what kind of day this
is, which risk matters most and why, and one thing to watch. Use only these figures and don't invent causes:
{facts}""", "risk_note")
ui.chat(facts, "risk")
