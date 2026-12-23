"""The look of the app, and the pieces every page shares."""
from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import ai

BLUE, ORANGE, TEAL, YELLOW, PINK = "#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"
INK, MUTED, LINE, SURFACE, AMBER = "#EDF2F7", "#A3B3C6", "#2E425C", "#1A293D", "#F5B83D"
UP, DOWN = "#5CC8A0", "#F08A7E"
DIVERGING = [[0, "#eb6263"], [0.5, "#26364B"], [1, "#338ced"]]

CSS = f"""<style>
.block-container {{ max-width: 1180px; padding-top: 3.2rem; padding-bottom: 4rem; }}
h1 {{ font-size: 1.9rem !important; font-weight: 600 !important; padding-bottom: .2rem !important; }}
h2 {{ font-size: 1.25rem !important; font-weight: 600 !important; padding-top: 1.6rem !important; }}
p.read {{ font-size: 1.2rem !important; line-height: 1.6; max-width: 48rem; margin: .5rem 0 1.2rem !important; color: {INK}; }}
p.read b {{ color: {AMBER}; font-weight: 600; font-variant-numeric: tabular-nums; }}
.strip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(108px, 1fr)); border-top: 1px solid {LINE};
          border-bottom: 1px solid {LINE}; margin: .4rem 0 1rem; }}
.strip > div {{ padding: .7rem .8rem .75rem 0; min-width: 0; }}
.strip .k {{ color: {MUTED}; font-size: .84rem; }}
.strip .v {{ font-size: 1.45rem; font-weight: 600; line-height: 1.3; font-variant-numeric: tabular-nums;
             overflow-wrap: anywhere; }}
.strip .n {{ color: {MUTED}; font-size: .8rem; line-height: 1.35; }}
.up {{ color: {UP}; }} .down {{ color: {DOWN}; }} .warn {{ color: {AMBER}; }}
.ticket {{ background: {SURFACE}; border-left: 4px solid {AMBER}; padding: 1rem 1.2rem; margin: .3rem 0 1rem; }}
.ticket .big {{ font-size: 1.35rem; font-weight: 600; }}
.ticket .small {{ color: {MUTED}; font-size: .92rem; }}
button[kind="primary"], button[kind="primaryFormSubmit"], button[kind="primary"] p, button[kind="primaryFormSubmit"] p {{
          color: #101B2B !important; font-weight: 600; }}
[data-baseweb="tag"], [data-testid="stMultiSelectTag"] {{ background-color: {LINE} !important; color: {INK} !important; }}
.headline {{ padding: .55rem 0; border-bottom: 1px solid {LINE}; }}
.headline a {{ color: {INK}; text-decoration: none; }} .headline a:hover {{ text-decoration: underline; }}
.headline .meta {{ color: {MUTED}; font-size: .8rem; }}
</style>"""


def style():
    st.markdown(CSS, unsafe_allow_html=True)


def read(html: str):
    """The plain-English line at the top of a page. Bold marks the numbers."""
    st.markdown(f"<p class='read'>{html}</p>", unsafe_allow_html=True)


def strip(items: list[tuple]):
    """A row of figures: (label, value, note, tone). Tone is up, down, warn or ''."""
    cells = ""
    for label, value, *rest in items:
        note, tone = (list(rest) + ["", ""])[:2]
        cells += (f"<div><div class='k'>{escape(str(label))}</div><div class='v {tone}'>{escape(str(value))}</div>"
                  f"<div class='n'>{escape(str(note))}</div></div>")
    st.markdown(f"<div class='strip'>{cells}</div>", unsafe_allow_html=True)


def tone(x) -> str:
    return "" if pd.isna(x) or x == 0 else "up" if x > 0 else "down"


def money(x: float) -> str:
    return f"{'-' if x < -0.5 else ''}${abs(x):,.0f}"


def chart(fig: go.Figure, height: int = 340, legend: bool = True, key: str | None = None, hover="x unified",
          grid: bool = True):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=30 if legend else 10, b=8), hovermode=hover, showlegend=legend,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=MUTED, size=13),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, font=dict(color=INK)),
        hoverlabel=dict(bgcolor=SURFACE, bordercolor=LINE, font=dict(color=INK)))
    fig.update_xaxes(showgrid=False, linecolor=LINE, zeroline=False, automargin=True)
    fig.update_yaxes(showgrid=grid, gridcolor=LINE, zerolinecolor="#5A708C", automargin=True)
    st.plotly_chart(fig, width="stretch", key=key, theme=None, config={"displayModeBar": False})


def lines(frame: pd.DataFrame, colours=None, fmt: str = ".2f", suffix: str = "") -> go.Figure:
    fig = go.Figure()
    for name, colour in zip(frame.columns, colours or [BLUE, ORANGE, TEAL, YELLOW, PINK]):
        fig.add_scatter(x=frame.index, y=frame[name], name=name, mode="lines", line=dict(color=colour, width=2),
                        hovertemplate=f"%{{y:{fmt}}}{suffix}")
    return fig


def bars(values: pd.Series, fmt: str = "+.2f", suffix: str = "", height: int | None = None, key: str | None = None):
    """Horizontal bars around zero, largest at the top, each labelled."""
    values = values.sort_values()
    fig = go.Figure(go.Bar(
        x=values, y=values.index, orientation="h", marker_color=[BLUE if v >= 0 else ORANGE for v in values],
        text=[f"{v:{fmt}}{suffix}" for v in values], textposition="outside", textfont=dict(color=INK),
        cliponaxis=False, hoverinfo="skip"))
    low, high = min(values.min(), 0), max(values.max(), 0)
    pad = (high - low or 1) * 0.36  # room for the labels outside the bars
    fig.update_xaxes(range=[low - 1.6 * pad * (low < 0), high + pad], showticklabels=False)
    fig.update_layout(bargap=0.35)
    fig.add_vline(x=0, line=dict(color="#5A708C", width=1))
    chart(fig, height or 46 + 32 * len(values), legend=False, key=key, hover=False, grid=False)


def correlation(frame: pd.DataFrame, key: str):
    fig = go.Figure(go.Heatmap(
        z=frame.values, x=frame.columns, y=frame.index, colorscale=DIVERGING, zmin=-1, zmax=1, xgap=2, ygap=2,
        text=frame.round(2).values, texttemplate="%{text:.2f}", textfont=dict(color=INK), showscale=False,
        hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    chart(fig, 60 + 38 * len(frame), legend=False, key=key, hover="closest", grid=False)


def market_table(prices: pd.DataFrame, snap: pd.DataFrame, names: list[str], key: str):
    """Every market on one row: price, move, how unusual it is, and the last quarter."""
    from .config import BY_NAME
    names = [n for n in names if n in snap.index]
    rows = pd.DataFrame({
        "Market": names,
        "Last": [f"{snap.loc[n, 'last']:,.{BY_NAME[n].decimals}f}" for n in names],
        "Move %": [round(snap.loc[n, "change"], 2) + 0.0 for n in names],
        "Versus normal": [round(snap.loc[n, "z"], 1) + 0.0 for n in names],
        "Last 3 months": [prices[n].dropna().tail(63).tolist() for n in names],
        "As of": [f"{snap.loc[n, 'date']:%d %b}" + (f", {snap.loc[n, 'days']}-day move" if snap.loc[n, "days"] > 1 else "")
                  + (", old" if snap.loc[n, "stale"] else "") for n in names]})
    styled = rows.style.map(lambda v: f"color: {UP if v > 0 else DOWN if v < 0 else INK}", subset=["Move %"])
    st.dataframe(styled, hide_index=True, width="stretch", key=key, height=38 + 35 * len(rows), column_config={
        "Last": st.column_config.TextColumn(alignment="right"),
        "Move %": st.column_config.NumberColumn(format="%+.2f"),
        "Versus normal": st.column_config.NumberColumn(
            format="%+.1f", help="Today's move divided by a normal day's move over the last 60 days. Beyond 2 is unusual."),
        "Last 3 months": st.column_config.LineChartColumn(y_min=None, y_max=None)})


def commentary(label: str, prompt: str, key: str, max_tokens: int = 450):
    """A button that asks the AI about the figures on this page."""
    if st.button(label, key=f"{key}_btn", disabled=not ai.ready(),
                 help=None if ai.ready() else "No OpenAI key is set, so AI commentary is off."):
        with st.spinner("Writing"):
            try:
                st.session_state[key] = ai.ask(prompt, max_tokens)
            except ai.Unavailable as e:
                st.session_state.pop(key, None)
                st.warning(str(e))
    if st.session_state.get(key):
        with st.container(border=True):
            st.markdown(st.session_state[key].replace("$", "\\$"))
            st.caption("Written by AI from the figures on this page. Check it before you use it.")


def chat(context: str, key: str, title: str = "Ask about this page"):
    with st.expander(title):
        history = st.session_state.setdefault(f"chat_{key}", [])
        for m in history:
            with st.chat_message(m["role"]):
                st.markdown(m["content"].replace("$", "\\$"))
        with st.form(f"chat_form_{key}", clear_on_submit=True, border=False):
            question = st.text_input("Your question", key=f"chat_q_{key}", max_chars=500)
            sent = st.form_submit_button("Ask", disabled=not ai.ready())
        if sent and question.strip():
            recent = "\n".join(f"{m['role']}: {m['content']}" for m in history[-6:])
            try:
                answer = ai.ask("You are an experienced sales and trading mentor. Answer in two to four plain sentences "
                                "and explain any jargon. Say so if the page data doesn't answer the question.\n\n"
                                f"Page data:\n{context}\n\nConversation so far:\n{recent}\n\nQuestion: {question}")
                history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
                st.rerun()
            except ai.Unavailable as e:
                st.warning(str(e))
        if not ai.ready():
            st.caption("Chat is off because no OpenAI key is set.")
