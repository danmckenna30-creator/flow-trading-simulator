from html import escape

import pandas as pd
import streamlit as st

from terminal import ai, feeds, live, news, signals, store, ui
from terminal.config import INSTRUMENTS

st.title("Macro Finance Terminal")

prices, source, uk, us, forwards, sonia = live.everything()
snap = feeds.snapshot(prices)


def pct(name):
    return f"<b>{snap.loc[name, 'change']:+.1f}%</b>"


# The read: today in plain words, built only from the data below it.
score, _ = signals.risk_score(snap)
sentences = []
if not snap.empty:
    big = snap[(snap["z"].abs() >= 1.5) & ~snap["stale"]].sort_values("z", key=abs, ascending=False).head(3)
    tone = {"Risk-on": "Markets are leaning risk-on.", "Risk-off": "Markets are leaning risk-off."}.get(
        signals.risk_label(score), "No clear risk-on or risk-off lean today.")
    sentences.append(tone)
    if len(big):
        sentences.append("Unusual moves: " + ", ".join(f"{escape(n)} {pct(n)}" for n in big.index) + ".")
    else:
        sentences.append("Nothing is moving much more than normal.")
slope = (uk["10Y"].iloc[-1] - uk["2Y"].iloc[-1]) * 100
when = f"yielded <b>{uk['10Y'].iloc[-1]:.2f}%</b> on {uk.index[-1]:%d %B}"  # published a few days late
sentences.append(f"The 10-year gilt {when}, "
                 f"<b>{signals.spread_bp(uk['10Y'], us['10Y']).iloc[-1]:+.0f}bp</b> against Treasuries, "
                 f"with UK 2s10s at <b>{slope:.0f}bp</b>.")
if len(forwards) and len(sonia):
    ahead = forwards.iloc[-1][12]
    sentences.append(f"Swaps put SONIA at <b>{ahead:.2f}%</b> in a year, against <b>{sonia.iloc[-1]:.2f}%</b> now.")
ui.read(" ".join(sentences))

if snap.empty:
    st.error("Prices aren't loading from Yahoo Finance or FRED. Yields below still work. Try again in a few minutes.")
else:
    ui.market_table(prices, snap, [i.name for i in INSTRUMENTS], "markets")
    st.caption("\"Versus normal\" is the move divided by a typical day's move over the last 60 days. Beyond 2 is unusual. "
               f"Source: {', '.join(sorted(set(source.values())))}, delayed.")

# Headlines
if news.due():
    with st.spinner("Checking for new headlines"):
        news.refresh()
frame, analysis = store.load_news(), store.load_analysis()

left, right = st.columns([3, 2], gap="large")
with left:
    st.header("Headlines")
    if frame.empty:
        checked = store.last_checked()
        st.info("No market headlines in the last 24 hours."
                + (f" Last checked {checked.tz_convert('Europe/London'):%d %b, %H:%M}." if checked is not None else "")
                if store.available() else "Headlines need a Google Sheets key and a GNews key. The README explains how.")
    else:
        everything = st.toggle(f"Show all {len(frame)}", key="all_news") if len(frame) > 6 else False
        for row in frame.head(None if everything else 6).itertuples():
            link = row.url if str(row.url).startswith("https://") or str(row.url).startswith("http://") else ""
            title = escape(str(row.headline))
            mood = "positive" if row.sentiment > 0.2 else "negative" if row.sentiment < -0.2 else "neutral"
            st.markdown(
                "<div class='headline'>" + (f"<a href='{escape(link, quote=True)}' target='_blank' rel='noopener'>{title}</a>"
                                             if link else title)
                + f"<div class='meta'>{row.date.tz_convert('Europe/London'):%a %H:%M}, {escape(str(row.source))}, "
                  f"{mood} wording</div></div>", unsafe_allow_html=True)
with right:
    st.header("What the headlines say")
    fresh = analysis and pd.notna(analysis.get("saved_at")) and \
        pd.Timestamp.now(tz="UTC") - analysis["saved_at"] < pd.Timedelta(hours=24)
    if fresh:
        ui.strip([("Theme", str(analysis.get("macro_theme", "")).capitalize()),
                  ("Headline mood", str(analysis.get("market_impact", "neutral")).capitalize())])
        st.markdown(str(analysis.get("summary", "")).replace("$", "\\$"))
        for point in list(analysis.get("key_points") or [])[:5]:
            st.markdown("- " + str(point).replace("$", "\\$"))
        n = analysis.get("headline_count")
        st.caption(f"AI summary{f' of {n} headlines' if n else ''}, "
                   f"{analysis['saved_at'].tz_convert('Europe/London'):%d %b, %H:%M}.")
    else:
        st.info("No summary: there haven't been enough fresh headlines in the last 24 hours."
                if store.available() and ai.ready() else "The AI summary needs an OpenAI key.")

st.header("Morning note")
table = "\n".join(f"{n}: {r['last']:.4g}, {r['change']:+.2f}%, {r['z']:+.1f} times a normal day" for n, r in snap.iterrows())
facts = (f"Prices:\n{table}\nUK 2Y {uk['2Y'].iloc[-1]:.2f}, 10Y {uk['10Y'].iloc[-1]:.2f}. "
         f"US 2Y {us['2Y'].iloc[-1]:.2f}, 10Y {us['10Y'].iloc[-1]:.2f}.\nHeadlines:\n"
         + ("\n".join(frame["headline"].head(10)) if not frame.empty else "None available."))
ui.commentary("Write a morning note", f"""Write a morning note for a London macro desk, under 180 words, in plain prose with
three short paragraphs: what moved and why it might have, what the curve and rates are saying, what to watch today.
Use only the facts below. Never invent a number, an event or a cause. If the headlines don't explain a move, say so.

{facts}""", "note", 400)
ui.chat(facts, "overview")
