import pandas as pd
import streamlit as st

from terminal import front_box, live, morning_box, signals, ui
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

# On a phone these stack in the order they're written: markets, releases, news, SONIA, the dropdown, podcasts.
left, right = st.columns([11, 9], gap="large")
with left:
    if snap.empty:
        st.error("Prices aren't loading from Yahoo Finance or FRED. Yields still work. Try again in a few minutes.")
    else:
        ui.market_table(prices, snap, [i.name for i in INSTRUMENTS], source)
    front_box.coming_up()
if morning_box.signed_in():
    with right:
        morning_box.show()
    left, right = st.columns(2, gap="large")
    with left:
        front_box.sonia(forwards, sonia)
    with right:
        front_box.gauge(uk, us)
else:                                                        # no brief, so the charts go beside the markets
    with right:
        front_box.sonia(forwards, sonia)
        front_box.gauge(uk, us)
morning_box.listen()
