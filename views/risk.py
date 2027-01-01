import json

import pandas as pd
import streamlit as st

from terminal import feeds, live, morning_box, signals, ui

prices, _ = live.prices()
snap = live.snapshot(prices)
score, parts = signals.risk_score(snap)
if snap.empty or pd.isna(score):
    ui.page("Risk")
    st.error("Prices aren't loading from Yahoo Finance or FRED. Try again in a few minutes.")
    st.stop()

label = signals.risk_label(score)
vix = snap.loc["VIX", "last"] if "VIX" in snap.index else None
history = prices["VIX"].dropna() if "VIX" in prices else pd.Series(dtype=float)
driver = parts.abs().idxmax()
named = driver.lower() if driver == "Copper" else driver
ui.page("Risk", f"Score {score:+.2f}, {label.lower()}")
ui.read(f"The biggest driver of the score is {named}, {'pulling it down' if parts[driver] < 0 else 'pushing it up'}."
        + (f" VIX is at {vix:.1f}, higher than on {(history < vix).mean():.0%} of days in the last two years." if vix else ""))

left, right = st.columns(2, gap="large")
with left:
    ui.section("What drives the score", "Each market's move in standard deviations, times its weight")
    ui.tap_bars(parts, key="drivers")
    ui.source("Tap one to open it. Weights: S&P 500 30%, VIX 20% in reverse, copper 20%, USD/JPY 15%, Brent 15%. Above +0.4 is risk-on, below -0.4 "
              "risk-off. The weights are a judgement, not an estimate.")
with right:
    ui.section("VIX", "Two years")
    ui.chart(ui.lines(history.to_frame("VIX"), fmt=".1f"), 220, legend=False, key="vix")
    ui.tags(["VIX"], key="vix_tag", before="Open")

ui.section("What moves together", "Correlation of daily returns")
frame = prices[[c for c in ("S&P 500", "FTSE 100", "VIX", "GBP/USD", "USD/JPY", "Brent crude", "Gold", "Copper") if c in prices]]
days = st.segmented_control("Trading days", [30, 60, 120, 250], default=60, key="corr_days") or 60
table = signals.return_correlation(frame, days)
ui.correlation(table, "risk_corr")
ui.strongest(table, "risk_pairs")
ui.source("The further from zero, the better one hedges the other. London closes before New York, so the FTSE's figures read a "
          "little low.")

saved = morning_box.brief()
active = signals.themes([f"{x['headline']}. {x['what']}" for x in saved["stories"]]) if saved else {}
if morning_box.signed_in():                                     # the brief is private, so its themes are too
    ui.section("Themes in the morning brief", f"{pd.Timestamp(saved['day']):%A %d %B}" if saved else "")
details = json.loads((feeds.DATA / "themes.json").read_text(encoding="utf-8"))
if morning_box.signed_in() and not active:
    ui.source("No risk themes in the latest brief.")
for name, hits in active.items():
    d = details[name]
    hits = list(dict.fromkeys(hits))
    with st.expander(f"{d['label']} ({len(hits)} {'stories' if len(hits) > 1 else 'story'})"):
        for title, field in (("Background", "what"), ("What a desk watches", "navigate"), ("How traders express it", "opportunity")):
            st.markdown(f"**{title}.** " + d[field].replace("$", "\\$"))
if active:
    ui.source("The stories are in the brief on the Overview page. The background is general teaching text, not a comment on today.")
