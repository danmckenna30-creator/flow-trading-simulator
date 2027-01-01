"""One yield, slope or spread in detail. Opened by tapping it in a table."""
import pandas as pd
import streamlit as st

from terminal import compare, compare_box, detail, live, rates, ui

S = st.session_state
r = rates.SLUGS.get(st.query_params.get("name", ""), rates.RATES["UK 10-year"])
st.query_params["name"] = r.slug                                   # so the address can be shared, and a refresh stays here
other = st.selectbox("Yield", list(rates.RATES), index=list(rates.RATES).index(r.name), label_visibility="collapsed", key=f"rate_pick_{r.slug}", width=360)
if other != r.name:
    ui.open_page(other)

s = live.line(r.name)
if len(s) < 30:
    ui.title(r.name, r.what, "", "")
    st.error("This one isn't loading. Try again in a few minutes.")
    st.stop()
f, weekly = rates.facts(r, s), r.slug == "us-credit-conditions"
level, change = (lambda x: rates.level(r, x)), (lambda x: rates.change(r, x))
ui.title(r.name, r.what, level(f["last"]), f"{change(f['day'])} on the {'week' if weekly else 'day'}")
ui.read(f"{rates.sentence(r, f)}" + ("" if weekly else f" A normal day is {abs(f['normal']):.1f}bp either way."))

# ── The chart ──

SPANS = ["1M", "3M", "6M", "YTD", "1Y", "5Y", "All"]
kept = S.get("rate_span_kept", "1Y")
span = st.segmented_control("Time frame", SPANS, default=kept, key=f"market_span_rate_{r.slug}", label_visibility="collapsed", required=True, width="stretch") or "1Y"
S["rate_span_kept"] = span
spot = st.container()
others = compare_box.pick(r.name, f"overlay_{r.slug}") if r.name in compare.CHOICES else []
with spot:
    if others:
        compare_box.draw([r.name, *others], span, key="rate_price")
    else:
        line = detail.since(s, span)
        ui.section(f"{change(rates.moved(r, line))} {detail.WORDS[span]}", "Going up means a higher yield and a lower bond price" if r.unit == "%" and "real" not in r.name and r.of else "")
        fig = ui.lines(detail.thin(line).to_frame(r.name), [ui.INK], fmt=".1f" if r.unit == "bp" else ".2f", suffix=r.unit)
        fig.update_yaxes(ticksuffix=r.unit)
        if line.min() < 0 < line.max():
            fig.add_hline(y=0, line=dict(color=ui.RULE, width=1))
        ui.chart(fig, 320, legend=False, key="rate_price")
        ui.source(f"{r.source}, to {s.index[-1].day} {s.index[-1]:%B %Y}." + (f" It starts in {s.index[0]:%B %Y}." if span == "All" else "") + (" Published about a day late." if r.of or r.slug.startswith("uk") else ""))
moves = [(label, rates.moved(r, detail.since(s, k))) for label, k in (("1 month", "1M"), ("3 months", "3M"), ("This year", "YTD"), ("1 year", "1Y"), ("5 years", "5Y"))]
ui.strip([(label, change(x)) for label, x in moves if pd.notna(x)], tight=True)

# ── Around it ──

left, right = st.columns(2, gap="large")
with left:
    ui.section("Where it sits", "Against the last year")
    ui.span_bar(f["low"], f["high"], f["place"], level)
    step = "week" if weekly else "day"
    ui.table([{"Last year": a, "": b, "When": c} for a, b, c in (
        ("High", level(f["high"]), f"{f['high_on']:%d %b %Y}"), ("Low", level(f["low"]), f"{f['low_on']:%d %b %Y}"), ("Average", level(f["average"]), ""),
        (f"Biggest rise in a {step}", change(f["up"][1]), f"{f['up'][0]:%d %b %Y}"), (f"Biggest fall in a {step}", change(f["down"][1]), f"{f['down'][0]:%d %b %Y}"))], left=("When",))
with right:
    ui.section("What it is")
    ui.read(r.about)
    ui.section("What moves it")
    st.markdown("\n".join(f"- {ui.plain(d)}" for d in r.drivers))
    ui.read(r.desk)
    ui.source("General background, not a comment on today.")

left, right = st.columns(2, gap="large")
with left:
    by_year = rates.years(r, s)
    if len(by_year):
        ui.section("Year by year", f"Change in each calendar year{', basis points' if r.unit else ''}. {by_year.index[-1]} is so far")
        ui.year_bars(by_year, key="rate_years", fmt="+.0f" if r.unit else "+.2f", suffix="bp" if r.unit else "")
with right:
    if not weekly:
        ui.section("What it moves with", "Correlation of daily moves, last 60 days both were published")
        found = rates.links(s, live.prices()[0]).head(8)
        if len(found):
            ui.tap_bars(found, key="rate_links")
            ui.source("1 means they always rise and fall together, -1 means always opposite. Tap one to open it.")
        else:
            ui.source("Market prices aren't loading right now.")
