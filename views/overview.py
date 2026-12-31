import pandas as pd
import streamlit as st

from terminal import live, morning_box, signals, ui
from terminal.config import INSTRUMENTS

prices, source, uk, us, forwards, sonia = live.everything()
snap = live.snapshot(prices)
ui.page("Macro Finance Terminal", f"{pd.Timestamp.now(tz='Europe/London'):%A %d %B %Y}")

# Today in plain words, built only from the data below it.
said = []
if not snap.empty:
    big = snap[(snap["z"].abs() >= 1.5) & ~snap["stale"] & ~snap["unsure"]].sort_values("z", key=abs, ascending=False).head(3)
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

# The news
left, right = st.columns([11, 9], gap="large") if morning_box.signed_in() else (None, st.container())
if left:
    with left:
        morning_box.show()
with right:
    morning_box.listen()
