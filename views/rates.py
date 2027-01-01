import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from terminal import live, signals, ui
from terminal.config import TENORS

uk, us, forwards, sonia = live.rates()
u, a = uk.iloc[-1], us.iloc[-1]
gap = signals.spread_bp(uk["10Y"], us["10Y"])
uk_slope, us_slope = (u["10Y"] - u["2Y"]) * 100, (a["10Y"] - a["2Y"]) * 100

ui.page("Rates", f"Gilts to {uk.index[-1]:%d %B}, Treasuries to {us.index[-1]:%d %B}")


def month(frame):
    move = signals.curve_move(frame)
    move = move[0].lower() + move[1:]
    return move if move.startswith("little") else f"a {move}"


ui.read(f"UK 2s10s is {uk_slope:.0f}bp and US 2s10s is {us_slope:.0f}bp. The past month brought {month(uk)} in gilts and {month(us)} "
        f"in Treasuries. Ten-year gilts pay {gap.iloc[-1]:+.0f}bp against Treasuries.")


def month_change(frame, tenor):
    return (frame[tenor].iloc[-1] - frame[tenor].iloc[-21]) * 100


def curve_rows(frame):
    last, rows = frame.iloc[-1], []
    for label, value, change in [(t, f"{last[t]:.3f}%", month_change(frame, t)) for t in TENORS] + [
            (name, f"{(last[far] - last[near]) * 100:.1f}bp", month_change(frame, far) - month_change(frame, near))
            for name, near, far in (("2s10s", "2Y", "10Y"), ("10s30s", "10Y", "30Y"))]:
        past = frame[label] if label in frame else frame[dict([("2s10s", "10Y"), ("10s30s", "30Y")])[label]] - frame[
            dict([("2s10s", "2Y"), ("10s30s", "10Y")])[label]]
        year = past.tail(250)
        rows.append({"": f"{label[:-1]}-year" if label in frame else label, "Last": value, "Month, bp": f"{change:+.0f}",
                     "Year range": f"{(year <= year.iloc[-1]).mean():.0%}"})
    return rows


def curve(country, frame):
    rows = curve_rows(frame)
    ui.tap_table(rows, [f"{country} {row['']}" for row in rows], key=f"curve_{country}")


left, right = st.columns([9, 11], gap="large")
with left:
    ui.section("Gilts")
    curve("UK", uk)
    ui.section("Treasuries")
    curve("US", us)
    ui.source("Tap one to open it. Year range: the share of the last 250 days at or below today's level.")
with right:
    ui.section("Curves today", "Yield by maturity, %")
    fig = go.Figure()
    for label, row, colour in (("Gilts", u, ui.BLUE), ("Treasuries", a, ui.ORANGE)):
        fig.add_scatter(x=[int(t[:-1]) for t in TENORS], y=[row[t] for t in TENORS], name=label, mode="lines+markers",
                        line=dict(color=colour, width=1.8), marker=dict(size=7), hovertemplate="%{y:.2f}%")
    fig.update_xaxes(tickvals=[2, 5, 10, 30], ticktext=TENORS)
    ui.chart(fig, 230, key="curves")
    if forwards.empty:
        ui.section("What swaps price for SONIA")
        ui.source("The Bank of England forward curve isn't loading. Try again later.")
    else:
        ui.section("What swaps price for SONIA", "Overnight forwards, %. Longer dates include a risk premium, so this is a price and "
                                                 "not a pure forecast.")
        ui.sonia_forwards(forwards, sonia, 230, key="forwards")
        ui.source(ui.sonia_forwards_note(forwards))
    ui.tags(["SONIA", "UK minus US 10-year", "US real yield", "US expected inflation", "US credit conditions"], key="rate_tags", before="Open")

ui.section("History")
choice, years = st.columns([3, 1])
series = choice.segmented_control("Show", ["2s10s", "10Y gilt minus Treasury", "10Y yields"], default="2s10s",
                                  key="rates_series", label_visibility="collapsed") or "2s10s"
span = years.selectbox("Period", ["1 year", "5 years", "10 years", "Since 2005"], index=1, label_visibility="collapsed")
if series == "2s10s":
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
    fig.add_hline(y=0, line=dict(color=ui.RULE, width=1))
ui.chart(fig, 330, legend=frame.shape[1] > 1, key="history")
last = frame.iloc[-1]
rank = " and ".join(f"{c} is higher than on {(frame[c] < last[c]).mean():.0%} of days" for c in frame)
ui.source(f"{rank} in this period. Gilts are Bank of England spot yields and Treasuries are Federal Reserve constant-maturity "
          "yields. The methods differ slightly, so treat small gaps with care.")
st.download_button("Download this series", frame.round(3).to_csv(), f"{series.lower().replace(' ', '_')}.csv", "text/csv")
