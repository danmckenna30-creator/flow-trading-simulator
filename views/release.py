"""One economic release: when it's next, what it's been, and how markets took it. Opened from Coming up."""
import pandas as pd
import streamlit as st

from terminal import detail, front_box, live, releases, ui

r = releases.SLUGS.get(st.query_params.get("name", ""), releases.RELEASES["US inflation (CPI)"])
st.query_params["name"] = r.slug                                   # so the address can be shared, and a refresh stays here
other = st.selectbox("Release", list(releases.RELEASES), index=list(releases.RELEASES).index(r.name), label_visibility="collapsed", key=f"release_pick_{r.slug}", width=360)
if other != r.name:
    ui.open_page(other)

now, calendar, got = front_box.clock(), live.release_dates(), live.release_results(r.key)
main = r.numbers[0]
last = got.get(main.code)
ui.title(r.name, r.source, releases.figure(main, last.iloc[-1]) if last is not None else "", f"{main.label}, {releases.about(r, last)}" if last is not None else "")
ui.read(r.measures)
due = calendar[(calendar["key"] == r.key) & (calendar["at"] > now)].head(4)
if len(due):
    first = due.iloc[0]
    about = releases.covers(r, first["period"])
    d = releases.day(first["at"], now)
    ui.read(f"Next: {d.lower() if d in ('Today', 'Tomorrow') else d} at {releases.when(first['at'])} UK time{f', for {about}' if about else ''}.")
    if len(due) > 1:
        ui.source("After that: " + ", ".join(f"{t.day} {t:%b}" for t in due["at"].dt.tz_convert("Europe/London").iloc[1:]) + ".")

# ── What it's been ──

if got:
    ui.section("Past results", "As revised since, so older figures can differ from the first ones published")
    span = st.segmented_control("Time frame", ["1Y", "5Y", "All"], default="5Y", key=f"market_span_release_{r.slug}", label_visibility="collapsed", required=True, width="stretch") or "5Y"
    shown = {n.label: detail.since(got[n.code], span) for n in r.numbers if n.code in got}
    unit = main.unit
    if len({n.unit for n in r.numbers}) > 1:                       # jobs added and the unemployment rate can't share a scale
        pick = st.segmented_control("Figure", list(shown), default=main.label, key=f"release_figure_{r.slug}", label_visibility="collapsed", required=True) or main.label
        shown, unit = {pick: shown[pick]}, next(n.unit for n in r.numbers if n.label == pick)
    suffix = {"k": "k", "bn": "bn"}.get(unit, "%")
    fig = ui.own_dates(shown, ",.0f" if unit == "k" else ".1f" if not releases.is_rate(main) else ".2f", suffix)
    if releases.is_rate(main):
        fig.update_traces(line_shape="hv")
    fig.update_yaxes(ticksuffix=suffix)
    ui.chart(fig, 260, legend=len(shown) > 1, key="release_past")
else:
    ui.source(f"Past results aren't loading from the {r.source} right now.")

# ── How markets took it ──

ui.section("How markets moved on the day", "Since 2025")
days = releases.past(calendar, r.key, now)
lines = {n: s for n in r.markets if len(s := live.line(n)) > 30}
sizes, each = releases.reaction(days, lines)
if sizes.empty:
    ui.source(f"There aren't enough past dates yet to say. It needs {releases.ENOUGH}, and there are {len(days)}.")
else:
    ui.read(releases.verdict(sizes))
    ui.tap_table([{"Size of move": x["name"], "Release days": releases.said(x["name"], x["on"], sign=False), "Other days": releases.said(x["name"], x["other"], sign=False), "Times bigger": f"{x['times']:.1f}"}
                  for x in sizes.to_dict("records")], sizes["name"].tolist(), key="release_sizes")
    ui.source(f"The average size of the day's move, up or down, over {int(sizes['n'].max())} releases. Other news came out on those days too, so not all of it is down to this. Tap one to open it.")
    ui.section("The last six")
    ui.table([{"": f"{d.day} {d:%b %y}"} | {n: (releases.said(n, x), x) for n, x in row.items()} for d, row in each.head(6).iterrows()], tones=())
    ui.source("The whole day's move, not just the minutes after. A dash means that day's price isn't published.")

# ── How to read it ──

left, right = st.columns(2, gap="large")
with left:
    ui.section("Above what was expected")
    ui.read(r.higher)
    ui.section("Below what was expected")
    ui.read(r.lower)
with right:
    ui.section("What to look at")
    ui.read(r.watch)
    ui.source("What usually happens, not a promise. Markets react to the gap between the result and what people expected, and there's no free source for forecasts.")

ui.section("What would happen if")
a, b, c = st.columns(3)
before = releases.figure(main, last.iloc[-1]) if last is not None else ""
previous, consensus, actual = a.text_input("Last time", before, key=f"prev_{r.slug}", max_chars=30), b.text_input("Expected", key=f"exp_{r.slug}", max_chars=30), c.text_input("Result", key=f"act_{r.slug}", max_chars=30)
ui.commentary("Walk me through it", f"""You are a senior trader teaching a junior. Release: {r.name}. Main figure: {main.label}.
Previous: {previous or 'not given'}. Consensus: {consensus or 'not given'}. Actual: {actual or 'not given'}.
In under 220 words, with short headed sections: first reaction across rates, FX and shares; what clients are likely to do;
what could reverse the move; how to say it in two sentences in an interview. If numbers are missing, explain both a hot and a
cold surprise. Give directions, and be clear that any sizes are rough.""", f"event_note_{r.key}", 500)
