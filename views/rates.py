import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from terminal import live, signals, ui
from terminal.config import TENORS

st.title("Rates")
uk, us, forwards, sonia = live.rates()
u, a = uk.iloc[-1], us.iloc[-1]
gap = signals.spread_bp(uk["10Y"], us["10Y"])
uk_slope, us_slope = (u["10Y"] - u["2Y"]) * 100, (a["10Y"] - a["2Y"]) * 100

ui.read(f"UK 2s10s is <b>{uk_slope:.0f}bp</b>, a {signals.curve_shape(uk_slope / 100).lower()} curve. "
        f"Over the last month: {signals.curve_move(uk).lower()}. "
        f"US 2s10s is <b>{us_slope:.0f}bp</b>, {signals.curve_move(us).lower()} over the same period. "
        f"Ten-year gilts pay <b>{gap.iloc[-1]:+.0f}bp</b> against Treasuries on {gap.index[-1]:%d %b}, "
        "the last day both were published.")


def month_change(frame, tenor):
    return (frame[tenor].iloc[-1] - frame[tenor].iloc[-21]) * 100


for name, frame, row in (("Gilts", uk, u), ("Treasuries", us, a)):
    st.header(name)
    ui.strip([(t, f"{row[t]:.2f}%", f"{month_change(frame, t):+.0f}bp in a month") for t in TENORS]
             + [("2s10s", f"{(row['10Y'] - row['2Y']) * 100:.0f}bp",
                 f"{month_change(frame, '10Y') - month_change(frame, '2Y'):+.0f}bp in a month")])

left, right = st.columns(2, gap="large")
with left:
    st.header("Curves today")
    fig = go.Figure()
    for label, row, colour in (("UK gilts", u, ui.BLUE), ("US Treasuries", a, ui.ORANGE)):
        fig.add_scatter(x=[int(t[:-1]) for t in TENORS], y=[row[t] for t in TENORS], name=label, mode="lines+markers",
                        line=dict(color=colour, width=2), marker=dict(size=9), hovertemplate="%{y:.2f}%")
    fig.update_xaxes(tickvals=[2, 5, 10, 30], ticktext=TENORS)
    fig.update_yaxes(ticksuffix="%")
    ui.chart(fig, key="curves")
with right:
    st.header("What swaps price for SONIA")
    if forwards.empty:
        st.info("The Bank of England forward curve isn't loading. Try again later.")
    else:
        latest, earliest = forwards.iloc[-1].dropna(), forwards.iloc[0].dropna()
        fig = go.Figure()
        fig.add_scatter(x=earliest.index, y=earliest, name=f"{forwards.index[0]:%d %b}", mode="lines",
                        line=dict(color=ui.MUTED, width=2, dash="dot"), hovertemplate="%{y:.2f}%")
        fig.add_scatter(x=latest.index, y=latest, name=f"{forwards.index[-1]:%d %b}", mode="lines",
                        line=dict(color=ui.BLUE, width=2), hovertemplate="%{y:.2f}%")
        if len(sonia):
            fig.add_hline(y=sonia.iloc[-1], line=dict(color=ui.AMBER, width=1),
                          annotation=dict(text=f"SONIA now {sonia.iloc[-1]:.2f}%", font=dict(color=ui.AMBER)),
                          annotation_position="bottom right")
        fig.update_xaxes(tickvals=[1, 12, 24, 36, 48, 60], ticktext=["1m", "1y", "2y", "3y", "4y", "5y"])
        fig.update_yaxes(ticksuffix="%")
        ui.chart(fig, key="forwards")
        st.caption("Overnight forward rates from the Bank of England's OIS curve. Longer dates include a risk premium, "
                   "so this is a price, not a pure forecast.")

st.header("Slope and spread over time")
choice, years = st.columns([3, 1])
series = choice.segmented_control("Show", ["2s10s slope", "10Y gilt minus Treasury", "10Y yields"], default="2s10s slope",
                                  key="rates_series") or "2s10s slope"
span = years.selectbox("Period", ["1 year", "5 years", "10 years", "Since 2005"], index=1)
if series == "2s10s slope":
    frame = pd.DataFrame({"UK": (uk["10Y"] - uk["2Y"]) * 100, "US": (us["10Y"] - us["2Y"]) * 100})
elif series == "10Y yields":
    frame = pd.DataFrame({"UK": uk["10Y"], "US": us["10Y"]})
else:
    frame = pd.DataFrame({"UK minus US": gap})
frame = frame.dropna()
if span != "Since 2005":
    frame = frame[frame.index > frame.index[-1] - pd.DateOffset(years=int(span.split()[0]))]
unit = "%" if series == "10Y yields" else "bp"
fig = ui.lines(frame, fmt=".2f" if unit == "%" else ".0f", suffix=unit)
fig.update_yaxes(ticksuffix=unit)
if unit == "bp":
    fig.add_hline(y=0, line=dict(color="#5A708C", width=1))
ui.chart(fig, 360, legend=frame.shape[1] > 1, key="history")
last = frame.iloc[-1]
rank = " and ".join(f"{c} is higher than {(frame[c] < last[c]).mean():.0%} of days" for c in frame)
st.caption(f"{rank} in this period. An inverted curve has often come before US recessions, with a long and uneven "
           "lag. Its record in the UK is weaker.")
st.download_button("Download this series", frame.round(3).to_csv(), f"{series.lower().replace(' ', '_')}.csv", "text/csv")

facts = (f"UK yields {u.to_dict()}, change over a month in bp { {t: round(month_change(uk, t)) for t in TENORS} }.\n"
         f"US yields {a.to_dict()}, change over a month in bp { {t: round(month_change(us, t)) for t in TENORS} }.\n"
         + (f"SONIA now {sonia.iloc[-1]:.2f}. Forward SONIA in 6, 12 and 24 months: "
            f"{[round(float(forwards.iloc[-1][m]), 2) for m in (6, 12, 24)]}." if len(forwards) and len(sonia) else ""))
ui.commentary("Explain these curves", f"""You are a rates strategist. In under 150 words of plain prose, explain what these
curves say about growth, inflation and policy in the UK and US, and what would change that view. Use only these figures:
{facts}""", "rates_note")
ui.chat(facts, "rates")
st.caption(f"Gilts: Bank of England, spot yields, {uk.index[-1]:%d %b %Y}. "
           f"Treasuries: Federal Reserve, constant maturity, {us.index[-1]:%d %b %Y}. The two use slightly different "
           "methods, so treat small gaps between them with care.")
