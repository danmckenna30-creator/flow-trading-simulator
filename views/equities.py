import pandas as pd
import streamlit as st

from terminal import live, ui
from terminal.config import CYCLICAL, DEFENSIVE, SECTORS

data = live.sectors()
names = [s for s in SECTORS.values() if s in data]
if "SPY" not in data or not names:
    ui.page("Equities")
    st.error("Share prices aren't loading from Yahoo Finance. Try again in a few minutes.")
    st.stop()
data = data.dropna(subset=["SPY"])
closes = data[names].dropna()
spy, today = data["SPY"], closes.pct_change().iloc[-1] * 100
before, latest = closes.index[-2], closes.index[-1]
gap_days = len(pd.bdate_range(before, latest)) - 1  # above 1 on holidays, or when Yahoo skips a day
when = f"On {latest:%d %B}" if gap_days <= 1 else f"From {before:%d} to {latest:%d %B}"
up = int((today > 0).sum())
year = spy[spy.index < f"{spy.index[-1].year}-01-01"]
ytd = (spy.iloc[-1] / year.iloc[-1] - 1) * 100 if len(year) else float("nan")
gap = today[[n for n in names if n in CYCLICAL]].mean() - today[[n for n in names if n in DEFENSIVE]].mean()
lead = "Cyclical sectors beat defensives, which fits a risk-on mood" if gap > 0.3 else \
    "Defensive sectors beat cyclicals, which fits a cautious mood" if gap < -0.3 else "Neither cyclicals nor defensives led"
ui.page("Equities", f"{latest:%d %B %Y}")
count = f"all {up}" if up == len(names) else f"{up} of {len(names)}"
ui.read(f"{when}, {count} US sectors rose, led by {today.idxmax().lower()} at {today.max():+.1f}%. {lead}.")

high = spy.tail(252).max()
ma50, ma200 = spy.rolling(50).mean().iloc[-1], spy.rolling(200).mean().iloc[-1]
items = [("SPY this year", f"{ytd:+.1f}%", "With dividends", ui.tone(ytd)),
         ("From one-year high", f"{(spy.iloc[-1] / high - 1) * 100:.1f}%"),
         ("Against 50-day average", f"{(spy.iloc[-1] / ma50 - 1) * 100:+.1f}%"),
         ("Against 200-day average", f"{(spy.iloc[-1] / ma200 - 1) * 100:+.1f}%")]
ui.strip(items)

left, right = st.columns(2, gap="large")
with left:
    ui.section("US sectors", "Latest day, %" if gap_days <= 1 else f"Since {before:%d %B}, %. A close is missing in between.")
    ui.tap_bars(today, suffix="%", key="sectors", opens=lambda name: f"{name} sector")
    ui.source("Tap a sector to open it.")
with right:
    if "RSP" in data:
        both = data[["RSP", "SPY"]].dropna().tail(252)
        ratio = both["RSP"] / both["SPY"]
        ui.section("Is the rally broad?", "The average S&P 500 share against the index, a year ago = 100")
        ui.chart(ui.lines((ratio / ratio.iloc[0] * 100).to_frame("Equal weight / market weight"), fmt=".1f"), 180,
                 legend=False, key="breadth")
        ui.source("Falling means a few very large companies are doing the work.")
    moves = data[names].dropna().pct_change().dropna().tail(126)
    line = ((moves > 0).sum(axis=1) - (moves < 0).sum(axis=1)).cumsum()
    ui.section("Sectors up minus sectors down", "Running total over six months, 11 sectors")
    ui.chart(ui.lines(line.to_frame("Up minus down"), fmt=".0f"), 170, legend=False, key="ad")

ui.section("SPY", "Price with its 50 and 200-day averages, $")
trend = pd.DataFrame({"SPY": spy, "50-day average": spy.rolling(50).mean(), "200-day average": spy.rolling(200).mean()}).tail(252)
ui.chart(ui.lines(trend, fmt=",.1f"), 320, key="trend")
ui.tags(["SPY", "S&P 500", "NASDAQ 100", "FTSE 100", "VIX"], key="share_tags", before="Open")
ui.source(f"Yahoo Finance, {data.index[-1]:%d %b %Y}. Sectors use the SPDR sector funds.")
