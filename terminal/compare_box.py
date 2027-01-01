"""Overlaying lines: the box under a chart where you pick them, and the chart they go on."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from . import compare, detail, live, ui

SPANS = [s for s in detail.SPANS if s != "1D"]                     # these use one price a day, so a day has nothing to draw


def pick(name: str, key: str) -> list[str]:
    """The lines to put on top of this one. None to start with."""
    return st.multiselect("Overlay", [n for n in compare.CHOICES if n != name], key=key, max_selections=compare.MOST - 1, placeholder="Overlay other lines on this chart",
                          label_visibility="collapsed")


def draw(names: list[str], span: str, key: str, height: int = 340):
    """The lines on one chart, then how far each has moved and how closely it follows the first."""
    lines = {n: live.line(n) for n in names}
    missing = [n for n, s in lines.items() if len(s) < 2]
    got = compare.together(lines, span)
    if missing:
        ui.source(f"Not loading right now: {', '.join(missing)}.")
    if not got:
        ui.source("There's nothing to draw for this period. Try a longer one.")
        return
    fig, both = go.Figure(), bool(got.prices and got.rates)
    colours = dict(zip(names, ui.SERIES))
    for group, unit, fmt, axis in ((got.prices, "%", "+.1f", "y"), (got.rates, got.unit, ".2f" if got.unit == "%" else ".0f", "y2" if both else "y")):
        for n, s in group.items():
            s = detail.thin(s)
            fig.add_scatter(x=s.index, y=s, name=n + (" (right)" if axis == "y2" else ""), mode="lines", line=dict(color=colours[n], width=1.8), yaxis=axis, hovertemplate=f"%{{y:{fmt}}}{unit}")
    fig.update_yaxes(ticksuffix="%" if got.prices else got.unit)
    if both:
        fig.update_layout(yaxis2=dict(overlaying="y", side="right", ticksuffix=got.unit, tickmode="auto", nticks=6))
    ui.section(f"{', '.join(got.change)}", f"Since {got.start.day} {got.start:%B %Y}")
    ui.chart(fig, height, key=key, right=8)
    levels = all(compare.RATES[n].unit == got.unit for n in got.rates)
    notes = ["Prices are the % change since the start."] if got.prices else []
    if got.rates:
        notes.append(f"Yields and spreads are {'at their real level' if levels else 'the change since the start, in basis points, because they come in different units'}{', on the right-hand scale' if both else ''}.")
    if both:
        notes.append("With two scales, where the lines cross doesn't mean anything.")
    if got.held_back:
        notes.append(f"It starts there because that's as far back as {got.held_back} goes.")
    ui.source(" ".join(notes))
    first = next(iter(got.change))
    ui.tap_table([{"": n, "Change": text, "To": f"{lines[n].index[-1]:%d %b}"} | ({f"Moves with {first}": "" if n == first else compare.words(got.links.get(n)) + (f" ({got.links[n]:+.2f})" if n in got.links else "")}
                  if len(got.change) > 1 else {}) for n, (_, text) in got.change.items()], list(got.change), key=f"{key}_table", left=(f"Moves with {first}",))
    if len(got.change) > 1:
        ui.source("How closely they move compares each day's move, not the shape of the lines. +1 is always together, -1 is always opposite. Markets close at different times, so links across countries read a little low.")
