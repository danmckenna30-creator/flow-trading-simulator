from html import escape

import pandas as pd
import streamlit as st

from terminal import ai, feeds, live, news, signals, store, ui
from terminal.config import INSTRUMENTS

prices, source, uk, us, forwards, sonia = live.everything()
snap = feeds.snapshot(prices)
ui.page("Macro Finance Terminal", f"{pd.Timestamp.now(tz='Europe/London'):%A %d %B %Y}")

# Today in plain words, built only from the data below it.
said = []
if not snap.empty:
    big = snap[(snap["z"].abs() >= 1.5) & ~snap["stale"]].sort_values("z", key=abs, ascending=False).head(3)
    if len(big):
        moves = [f"{n[0].lower() + n[1:] if n.split()[0] in ('Natural', 'Gold', 'Silver', 'Copper', 'Corn', 'Wheat') else n} "
                 f"({big.loc[n, 'change']:+.1f}%)" for n in big.index]
        said.append(("Unusual moves today: " if len(big) > 1 else "One unusual move today: ") + ", ".join(moves) + ".")
    else:
        said.append("Nothing is moving much more than normal.")
said.append(f"Ten-year gilts yielded {uk['10Y'].iloc[-1]:.2f}% on {uk.index[-1]:%d %B}, "
            f"{signals.spread_bp(uk['10Y'], us['10Y']).iloc[-1]:+.0f}bp against Treasuries.")
ui.read(" ".join(said))

left, right = st.columns([11, 9], gap="large")
with left:
    if snap.empty:
        st.error("Prices aren't loading from Yahoo Finance or FRED. Yields still work. Try again in a few minutes.")
    else:
        ui.market_table(prices, snap, [i.name for i in INSTRUMENTS], source)
with right:
    if len(forwards) and len(sonia):
        now, ahead = sonia.iloc[-1], forwards.iloc[-1][12]
        ui.section(f"Swaps put SONIA at {ahead:.2f}% in a year, from {now:.2f}%", "Overnight SONIA forwards, %")
        ui.sonia_forwards(forwards, sonia, 230, key="forwards")
        ui.source(ui.sonia_forwards_note(forwards))
    slopes = pd.DataFrame({"UK": (uk["10Y"] - uk["2Y"]) * 100, "US": (us["10Y"] - us["2Y"]) * 100}).dropna().tail(500)
    ui.section(f"2s10s: UK {slopes['UK'].iloc[-1]:.0f}bp, US {slopes['US'].iloc[-1]:.0f}bp", "10-year minus 2-year yield, bp, two years")
    ui.chart(ui.lines(slopes, fmt=".0f", suffix="bp"), 230, key="slopes")
    ui.source(f"Bank of England, Federal Reserve. To {slopes.index[-1]:%d %B}, the last day both were published.")

# Headlines
if news.due():
    with st.spinner("Checking for new headlines"):
        news.refresh()
frame, analysis = store.load_news(), store.load_analysis()
left, right = st.columns([11, 9], gap="large")
with left:
    ui.section("Headlines", "Last 24 hours, macro and markets")
    if frame.empty:
        checked = store.last_checked()
        ui.source(("No market headlines in the last 24 hours."
                   + (f" Last checked {checked.tz_convert('Europe/London'):%d %b, %H:%M}." if checked is not None else ""))
                  if store.available() else "Headlines need a Google Sheets key and a GNews key. The README explains how.")
    else:
        everything = st.toggle(f"Show all {len(frame)}", key="all_news") if len(frame) > 8 else False
        rows = ""
        for row in frame.head(None if everything else 8).itertuples():
            link = row.url if str(row.url).startswith(("https://", "http://")) else ""
            title = escape(str(row.headline))
            rows += ("<div class='headline'>" + (f"<a href='{escape(link, quote=True)}' target='_blank' rel='noopener'>{title}</a>"
                                                  if link else title)
                     + f"<div class='meta'>{row.date.tz_convert('Europe/London'):%a %H:%M}, {escape(str(row.source))}</div></div>")
        ui.html(rows)
with right:
    fresh = analysis and pd.notna(analysis.get("saved_at")) and \
        pd.Timestamp.now(tz="UTC") - analysis["saved_at"] < pd.Timedelta(hours=24)
    ui.section("Brief", f"Written by AI from the headlines, {analysis['saved_at'].tz_convert('Europe/London'):%d %b, %H:%M}"
               if fresh else "")
    if fresh:
        st.markdown(str(analysis.get("summary", "")).replace("$", "\\$"))
        points = [str(x).replace("$", "\\$") for x in list(analysis.get("key_points") or [])[:4]]
        st.markdown("\n".join(f"- {x}" for x in points))
    else:
        ui.source("There haven't been enough fresh headlines in the last 24 hours to write one."
                  if store.available() and ai.ready() else "The brief needs an OpenAI key.")
