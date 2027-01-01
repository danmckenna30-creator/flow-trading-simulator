"""One market in detail. Opened by tapping it in a table."""
import json

import numpy as np
import pandas as pd
import streamlit as st

from terminal import compare_box, detail, feeds, live, ui
from terminal.config import BY_NAME, INSTRUMENTS, MARKET_PAGES, MARKET_SLUGS

S = st.session_state
SHORT = ("1D", "1W", "1M")
i = MARKET_SLUGS.get(st.query_params.get("name", ""), INSTRUMENTS[0])
st.query_params["name"] = i.slug                                # so the address can be shared, and a refresh stays here
other = st.selectbox("Market", list(MARKET_PAGES), index=list(MARKET_PAGES).index(i.name), label_visibility="collapsed", key=f"market_pick_{i.slug}", width=360)
if other != i.name:
    ui.open_page(other)

prices, source = live.prices()
daily = live.line(i.name)
words = json.loads((feeds.DATA / "markets.json").read_text(encoding="utf-8"))[i.name]
if len(daily) < 30:
    ui.title(i.name, words["what"], "", "")
    st.error("Prices for this one aren't loading. Try again in a few minutes.")
    st.stop()

snap, facts = live.snapshot(daily.tail(300).to_frame(i.name)).loc[i.name], detail.facts(daily)
exact = live.exact_contract(i.ticker)                          # a future's own delivery month, so short moves don't mix two contracts
ticker, same = exact or (i.ticker, daily)
price = lambda v: f"{v:,.{i.decimals}f}"
gap = " since the last close we have" if snap["days"] > 1 else " on the day"
ui.title(i.name, words["what"], price(snap["last"]), f"{snap['change']:+.2f}%{gap}", ui.tone(round(snap["change"], 2)))
if i.ticker.endswith("=F"):
    ui.estimate(live.estimate(i.ticker, live.market_minutes(ticker, "5m")), price)
ui.read(detail.sentence(i.name, facts, np.nan if snap["unsure"] else snap["z"]))
if snap["switched"]:
    ui.read(f"Yahoo has moved on to the next delivery month. The old one closed at {price(daily.iloc[-2])} and this one at {price(snap['before'])}, so the day's move compares this contract with itself.")
elif snap["unsure"]:
    ui.source("This couldn't be checked for a change of contract, so the day's move may not be a real one.")

# ── The chart ──────────────────────────────────────────────────────────────

if S.get("market_open") != i.slug:                              # just arrived, so start on the time frame they used last
    S.update(market_open=i.slug, market_start=S.get("market_span_kept", "6M"))
span = st.segmented_control("Time frame", list(detail.SPANS), default=S["market_start"], key=f"market_span_{i.slug}", label_visibility="collapsed", required=True, width="stretch") or "6M"
S["market_span_kept"] = span


def price_chart():
    """The price on its own, with prices through the day on the short time frames."""
    inside, note = pd.Series(dtype=float), ""
    if span in SHORT:
        inside = detail.session(live.market_minutes(ticker, "1h" if span == "1M" else "5m"), span)
        if len(inside) < 2:
            note = f"Prices through the day aren't loading, so this is {'the last week of' if span == '1D' else 'daily'} closes. "
    if len(inside) > 1:
        line = inside
        moved = snap["change"] if span == "1D" else detail.change(pd.concat([detail.since(same, span).iloc[:1], inside.iloc[-1:]]))
        note = f"{'Every hour' if span == '1M' else 'Every five minutes'}, London time, to {line.index[-1]:%d %B at %H:%M}. "
    else:
        window = detail.since(same if span in SHORT else daily, "1W" if span == "1D" else span)
        line, moved = window, snap["change"] if span == "1D" else detail.change(window)
    shown = {"Price": detail.thin(line)}
    if len(inside) < 2 and span not in (*SHORT, "All") and st.toggle("50 and 200-day averages", key="market_averages"):
        shown |= {f"{n}-day average": detail.thin(daily.rolling(n).mean().loc[line.index[0]:]) for n in (50, 200)}
    heads = None
    if len(inside) > 1 and span != "1D":                            # nights and weekends are left out, so the line doesn't draw a slope while it's shut
        heads = [f"{t:%a} {t.day} {t:%b, %H:%M}" for t in line.index]
        shown = {"Price": line.reset_index(drop=True)}
    fig = ui.lines(pd.DataFrame(shown), [ui.INK, ui.BLUE, ui.ORANGE], fmt=f",.{i.decimals}f")
    if span == "1D" and len(inside) > 1 and snap["days"] == 1 and inside.index[-1].normalize() == daily.index[-1]:
        fig.add_hline(y=snap["before"], line=dict(color=ui.RULE, width=1, dash="dash"), annotation=dict(text="Last close", font=dict(color=ui.MUTED)), annotation_position="top left")
    if heads:
        at, named = detail.day_marks(line)
        fig.update_xaxes(tickvals=at, ticktext=named, tickangle=0)
    steep = span == "All" and line.min() > 0 and line.max() / line.min() > 20
    if steep:
        fig.update_yaxes(type="log", dtick=1)
    grown = f"{1 + moved / 100:,.0f} times what it was" if moved >= 1000 else f"{moved:+.1f}%"
    ui.section(f"{grown} {'when' if moved >= 1000 else detail.WORDS[span]}{' the data starts' if moved >= 1000 else ''}" if pd.notna(moved) else detail.WORDS[span].capitalize())
    ui.chart(fig, 320, legend=len(shown) > 1, key="market_price", heads=heads)
    ui.source(note + ("Each step up the side is ten times the one below, so equal % moves look equal. " if steep else "")
              + (f"Prices start in {line.index[0]:%B %Y}. " if span == "All" else "")
              + ("" if not i.ticker.endswith("=F") else "This follows one delivery month. " if exact and span in SHORT else
                 "Nearest delivery month, which can jump when Yahoo moves on to the next one. ") + f"{'' if i.name in BY_NAME or span in SHORT else 'Past prices are adjusted for dividends. '}{source.get(i.name, 'Yahoo Finance')}, delayed.")


spot = st.container()
others = compare_box.pick(i.name, f"overlay_{i.slug}")
with spot:
    if others:
        compare_box.draw([i.name, *others], "1W" if span == "1D" else span, key="market_price")
        if span == "1D":
            ui.source("Overlaid lines use one price a day, so this shows a week.")
    else:
        price_chart()

moves = [(label, detail.change(detail.since(same if s in SHORT else daily, s))) for label, s in (("1 week", "1W"), ("1 month", "1M"), ("3 months", "3M"), ("This year", "YTD"), ("1 year", "1Y"), ("5 years", "5Y"))]
ui.strip([(label, f"{round(x, 1) + 0.0:+.1f}%", "", ui.tone(round(x, 1))) for label, x in moves if pd.notna(x)], tight=True)

# ── Around it ──────────────────────────────────────────────────────────────

left, right = st.columns(2, gap="large")
with left:
    ui.section("Where it sits", "Against its last year of closing prices")
    ui.span_bar(facts["low"], facts["high"], facts["place"], price)
    rows = [("One-year high", price(facts["high"]), f"{facts['high_on']:%d %b %Y}"), ("One-year low", price(facts["low"]), f"{facts['low_on']:%d %b %Y}"),
            *((f"{n}-day average", price(a), f"Now {abs(facts['against'][n]):.1f}% {'above' if facts['against'][n] >= 0 else 'below'} it") for n, a in facts["average"].items() if pd.notna(a)),
            ("Biggest drop from a high", f"{facts['worst_fall']:.1f}%", f"Lowest on {facts['worst_on']:%d %b %Y}"),
            ("Best day", f"{facts['best_day'][1]:+.1f}%", f"{facts['best_day'][0]:%d %b %Y}"), ("Worst day", f"{facts['worst_day'][1]:+.1f}%", f"{facts['worst_day'][0]:%d %b %Y}")]
    ui.table([{"Last year": a, "": b, "When": c} for a, b, c in rows], left=("When",))
    if i.ticker.endswith("=F"):
        ui.source("Some of the biggest days can be a change of contract and not a real move.")
with right:
    ui.section("What it is")
    ui.read(words["about"])
    ui.section("What moves it")
    st.markdown("\n".join(f"- {ui.plain(d)}" for d in words["drivers"]))
    ui.read(words["desk"])
    ui.source("General background, not a comment on today.")

left, right = st.columns(2, gap="large")
with left:
    ui.section(f"A normal day is {facts['normal_day']:.1f}% either way", "How much it has been moving over 20 days, as a yearly %, two years")
    ui.chart(ui.lines(detail.volatility(daily).to_frame("Volatility"), fmt=".0f", suffix="%"), 220, legend=False, key="market_vol")
    ui.source(f"Over the last 60 days it's {facts['vol']:.0f}% a year, against {facts['usual_vol']:.0f}% for the last year.")
with right:
    links = detail.neighbours(prices if i.name in prices else prices.join(daily.rename(i.name)), i.name).head(8)
    ui.section("What it moves with", "Correlation of daily returns, last 60 trading days")
    if len(links):
        ui.tap_bars(links, key="market_links")
        ui.source("1 means they always move together, -1 means always opposite, 0 means no link. These are the eight strongest. Tap one to open it.")
    else:
        ui.source("There aren't enough prices for the other markets right now.")

left, right = st.columns(2, gap="large")
with left:
    by_year = detail.years(daily)
    if len(by_year):
        ui.section("Year by year", f"Change in each calendar year, %. {by_year.index[-1]} is so far")
        ui.year_bars(by_year, key="market_years")
with right:
    held = live.fund_position(i.name)
    if held is not None:
        now = held.iloc[-1] * 100
        ui.section(f"Speculators are {'long' if now >= 0 else 'short'}, {abs(now):.0f}% of the market", "Longs minus shorts as a % of all open contracts, weekly, five years")
        ui.chart(ui.lines((held[held.index >= held.index[-1] - pd.DateOffset(years=5)] * 100).to_frame("Speculators"), [ui.ORANGE], fmt="+.1f", suffix="%"), 220, legend=False, key="market_held")
        ui.source(f"US regulator (CFTC), positions on {held.index[-1]:%d %B %Y}. That's higher than {(held.tail(260) < held.iloc[-1]).mean():.0%} of weeks in five years. "
                  "When nearly everyone is on one side, there are fewer people left to push it further.")
