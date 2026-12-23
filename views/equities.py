import pandas as pd
import streamlit as st

from terminal import live, ui
from terminal.config import CYCLICAL, DEFENSIVE, SECTORS

st.title("Equities")
data = live.sectors()
names = [s for s in SECTORS.values() if s in data]
if "SPY" not in data or not names:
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
ui.read(f"{when}, <b>{up} of {len(names)}</b> US sectors rose, led by {today.idxmax().lower()} at <b>{today.max():+.1f}%</b>. {lead}.")

high = spy.tail(252).max()
ma50, ma200 = spy.rolling(50).mean().iloc[-1], spy.rolling(200).mean().iloc[-1]
items = [("SPY this year", f"{ytd:+.1f}%", "With dividends", ui.tone(ytd)),
         ("From one-year high", f"{(spy.iloc[-1] / high - 1) * 100:.1f}%"),
         ("Against 50-day average", f"{(spy.iloc[-1] / ma50 - 1) * 100:+.1f}%"),
         ("Against 200-day average", f"{(spy.iloc[-1] / ma200 - 1) * 100:+.1f}%")]
ui.strip(items)

left, right = st.columns(2, gap="large")
with left:
    st.header("Sectors, latest day" if gap_days <= 1 else f"Sectors since {before:%d %B}")
    ui.bars(today, suffix="%", key="sectors")
    if gap_days > 1:
        st.caption("This covers more than one day, because there is no closing price for the day between.")
with right:
    st.header("Is the rally broad?")
    if "RSP" in data:
        both = data[["RSP", "SPY"]].dropna().tail(252)
        ratio = both["RSP"] / both["SPY"]
        ui.chart(ui.lines((ratio / ratio.iloc[0] * 100).to_frame("Equal weight / market weight"), fmt=".1f"), 220,
                 legend=False, key="breadth")
        st.caption("The average S&P 500 share against the index, start of the year shown = 100. Falling means a few very "
                   "large companies are doing the work.")
    moves = data[names].dropna().pct_change().dropna().tail(126)
    line = ((moves > 0).sum(axis=1) - (moves < 0).sum(axis=1)).cumsum()
    ui.chart(ui.lines(line.to_frame("Sectors up minus down"), fmt=".0f"), 200, legend=False, key="ad")
    st.caption("Running total of sectors up minus sectors down over six months. It covers the 11 sectors, not 500 shares.")

st.header("SPY and its trend")
trend = pd.DataFrame({"SPY": spy, "50-day average": spy.rolling(50).mean(), "200-day average": spy.rolling(200).mean()}).tail(252)
ui.chart(ui.lines(trend, fmt=",.1f"), 360, key="trend")

facts = (f"Sector moves today in %: {today.round(2).to_dict()}. SPY this year {ytd:+.1f}%, from one-year high "
         f"{(spy.iloc[-1] / high - 1) * 100:.1f}%, against 50-day average {(spy.iloc[-1] / ma50 - 1) * 100:+.1f}%, "
         f"against 200-day {(spy.iloc[-1] / ma200 - 1) * 100:+.1f}%. {lead}.")
ui.commentary("Write an equity note", f"""You are an equity strategist. In under 120 words of plain prose, say how healthy
this market looks, what the sector split suggests, and one thing to watch. Use only these figures:
{facts}""", "eq_note")
ui.chat(facts, "equities")
st.caption(f"Yahoo Finance, {data.index[-1]:%d %b %Y}. Sectors use the SPDR sector funds.")
