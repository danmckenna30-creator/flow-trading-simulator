"""The two charts on the front page: where swaps put SONIA, and the one you pick."""
from __future__ import annotations

import streamlit as st

from . import gauges, live, store, ui

S = st.session_state


def sonia(forwards, overnight):
    if len(forwards) and len(overnight):
        now, ahead = overnight.iloc[-1], forwards.iloc[-1][12]
        ui.section(f"Swaps put SONIA at {ahead:.2f}% in a year, from {now:.2f}%", "Overnight SONIA forwards, %")
        ui.sonia_forwards(forwards, overnight, 230, key="forwards")
        ui.source(ui.sonia_forwards_note(forwards))
        ui.tags(["SONIA"], key="front_sonia", before="Open")


def _picked():
    S["front_gauge"] = S["front_pick"]
    if S.get("username"):
        store.save_user(S["username"], "front_gauge", S["front_gauge"])


def gauge(uk, us):
    """The dropdown. It opens on the last one you picked if you're signed in."""
    head, names = st.container(), list(gauges.GAUGES)
    last = S.get("front_gauge") if S.get("front_gauge") in names else gauges.FIRST
    g = gauges.GAUGES[st.selectbox("Show", names, index=names.index(last), key="front_pick", on_change=_picked, label_visibility="collapsed")]
    got = gauges.lines(g, uk, us, live.fred_line(g.fred) if g.fred else None)
    with head:
        ui.section(gauges.heading(g, got) if got else g.name, f"{g.unit or 'Index'}, past two years")
    if not got:
        ui.source("This one isn't loading. Try again in a few minutes, or pick another.")
        return
    ui.chart(ui.own_dates(got, ".0f" if g.unit == "bp" else ".2f", g.unit), 230, legend=len(got) > 1, key="gauge")
    ui.read(gauges.reading(got))
    ui.source(f"{g.means} {g.source}.")
    ui.tags(gauges.pages(g), key="front_gauge_tags", before="Open")
