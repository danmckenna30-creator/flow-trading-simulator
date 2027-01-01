"""The look of the app, and the pieces every page shares."""
from __future__ import annotations

import math
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import ai, compare, feeds
from . import lessons
from .config import BY_NAME, MARKET_PAGES
from .rates import RATES
from .releases import RELEASES

# Chart colours, in order. They pass a colour-blindness check on black.
BLUE, ORANGE, GREEN, YELLOW, PINK = SERIES = ["#4A9EF0", "#DF7F2B", "#2FB37A", "#BC9720", "#D9689B"]
INK, MUTED, LINE, RULE, AMBER = "#E6E6E6", "#9A9A9A", "#2B2B2B", "#6E6E6E", "#FF9F43"
UP, DOWN = "#63D471", "#FF6B5E"
DIVERGING = [[0, "#B4501F"], [0.5, "#161616"], [1, "#2468A8"]]
BODY, NUMBERS = "'IBM Plex Sans Condensed', sans-serif", "'IBM Plex Mono', monospace"

CSS = f"""<style>
[data-testid="stMainBlockContainer"].block-container {{ max-width: 1440px; margin: 0 auto 0 0; padding: 4.4rem 1.5rem 4rem; }}
[data-testid="stMain"] {{ align-items: flex-start; }}
[data-testid="stVerticalBlock"] {{ gap: .65rem; }}
[data-testid="stMarkdownContainer"]:has(> .x) {{ margin-bottom: 0; }}
.mast {{ display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; border-bottom: 1px solid {RULE};
         padding-bottom: .35rem; color: {MUTED}; font-size: .9rem; }}
.mast h1 {{ font-size: 1.15rem !important; font-weight: 600 !important; padding: 0 !important; margin: 0 !important; color: {INK}; }}
p.read {{ font-size: 1.02rem !important; line-height: 1.5; max-width: 52rem; margin: 0 0 .2rem !important; color: {INK}; }}
.sec {{ border-top: 1px solid {RULE}; padding-top: .4rem; margin-top: .5rem; }}
.sec h2 {{ font-size: 1rem !important; font-weight: 600 !important; line-height: 1.35 !important; padding: 0 !important; margin: 0 !important; }}
.sec p, p.src {{ color: {MUTED}; font-size: .84rem !important; line-height: 1.4; margin: 0 !important; max-width: 46rem; }}
.wide {{ overflow-x: auto; }}
table.t, .t thead, .t tr {{ border: 0 !important; }}
table.t {{ width: 100%; border-collapse: collapse; font-size: .9rem; margin: 0; }}
.t th {{ font-weight: 400; color: {MUTED}; font-size: .82rem; text-align: right; border: 0; border-bottom: 1px solid {RULE};
         padding: .15rem 0 .25rem .8rem; white-space: nowrap; vertical-align: bottom; }}
.t td {{ text-align: right; border: 0; border-bottom: 1px solid {LINE}; padding: .17rem 0 .17rem .8rem; line-height: 1.45; }}
.t td.n {{ font-family: {NUMBERS}; font-size: .86rem; white-space: nowrap; }}
.t th.l, .t td.l {{ text-align: left; padding-left: 0; }}
.t th.l:not(:first-child), .t td.l:not(:first-child) {{ padding-left: .9rem; }}
.t tr.g td {{ color: {AMBER}; font-weight: 600; text-align: left; padding: .5rem 0 .15rem; }}
.t tr.total td {{ border-top: 1px solid {RULE}; font-weight: 600; }}
.t svg {{ display: block; margin-left: auto; }}
.strip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(112px, 1fr)); border-bottom: 1px solid {LINE}; }}
.strip.tight {{ grid-template-columns: repeat(auto-fit, minmax(72px, 1fr)); }} .strip.tight .v {{ font-size: .98rem; }}
.strip > div {{ padding: .35rem .8rem .45rem 0; min-width: 0; }}
.strip .k, .strip .n {{ color: {MUTED}; font-size: .82rem; line-height: 1.35; }}
.strip .v {{ font-family: {NUMBERS}; font-size: 1.12rem; font-weight: 500; line-height: 1.4; overflow-wrap: anywhere; }}
.up {{ color: {UP}; }} .down {{ color: {DOWN}; }} .quiet {{ color: {MUTED}; }}
.two {{ display: grid; grid-template-columns: 1fr 1fr; border: 1px solid {RULE}; }}
.two > div {{ padding: .45rem .8rem .5rem; color: {MUTED}; font-size: .84rem; }}
.two > div + div {{ border-left: 1px solid {RULE}; }}
.two .p {{ font-family: {NUMBERS}; font-size: 1.45rem; line-height: 1.35; }}
.two .live {{ background: #1C1C1C; color: {INK}; }}
.result {{ font-size: .95rem; line-height: 1.45; }}
.headline {{ padding: .4rem 0; border-bottom: 1px solid {LINE}; line-height: 1.4; }}
.headline a {{ color: {INK} !important; text-decoration: none; }} .headline a:hover {{ text-decoration: underline; }}
.headline b {{ font-weight: 600; }} .headline .why {{ color: {MUTED}; font-size: .92rem; }} .headline a.from {{ color: {BLUE} !important; text-decoration: underline; }}
.headline .meta {{ color: {MUTED}; font-size: .8rem; }}
button[kind="primary"], button[kind="primaryFormSubmit"] {{ background: {INK} !important; border-color: {INK} !important; }}
button[kind="primary"] p, button[kind="primaryFormSubmit"] p {{ color: #000 !important; font-weight: 600; }}
[data-testid="stAlertContainer"] {{ background: transparent !important; border: 1px solid {RULE}; color: {INK} !important; padding: .6rem .8rem; }}
[data-testid="stAlertContainer"] p {{ color: {INK} !important; }}
[data-testid="stMultiSelect"] [data-baseweb="tag"], [data-testid="stMultiSelectTag"], [data-testid="stMultiSelect"] span:has(> span) {{
  background: {LINE} !important; color: {INK} !important; }}
.title {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; }}
.title h2 {{ font-size: 1.5rem !important; font-weight: 600 !important; line-height: 1.2 !important; padding: 0 !important; margin: 0 !important; }}
.title p {{ color: {MUTED}; font-size: .84rem !important; margin: 0 !important; line-height: 1.4; }}
.title .r {{ text-align: right; white-space: nowrap; }} .title .r b {{ font-family: {NUMBERS}; font-size: 1.3rem; font-weight: 500; line-height: 1.2; }}
.title .r p.up {{ color: {UP}; }} .title .r p.down {{ color: {DOWN}; }}
.verdict {{ border: 1px solid {RULE}; border-left: 4px solid {RULE}; padding: .55rem .8rem .6rem; }}
.verdict.up {{ border-left-color: {UP}; }} .verdict.down {{ border-left-color: {DOWN}; }} .verdict.doubt {{ border-left-color: {AMBER}; }}
.verdict b {{ display: block; font-size: 1.5rem; font-weight: 600; line-height: 1.25; }} .verdict span {{ color: {INK}; font-size: 1rem; line-height: 1.45; }}
.guess {{ border: 1px dashed {AMBER}; padding: .45rem .8rem .5rem; }} .guess b {{ display: block; color: {AMBER}; font-family: {NUMBERS}; font-weight: 500; font-size: 1.05rem; }}
.guess span {{ color: {MUTED}; font-size: .84rem; line-height: 1.4; }}
.check {{ padding: .4rem 0 .45rem; border-bottom: 1px solid {LINE}; }}
.check div {{ display: flex; justify-content: space-between; gap: 1rem; font-size: .95rem; }} .check b {{ font-weight: 600; white-space: nowrap; }}
.check p {{ color: {MUTED}; font-size: .84rem !important; line-height: 1.4; margin: 0 !important; }}
.st-key-remember_me, [data-testid="stElementContainer"]:has(> .st-key-remember_me) {{ position: absolute; height: 0; }}
.ask {{ color: {AMBER}; }}
.mt-chart {{ position: relative; width: 100%; overflow: hidden; }}
.mt-touch {{ position: absolute; left: 0; right: 0; touch-action: pan-y; cursor: crosshair; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none;
             -webkit-tap-highlight-color: transparent; }}
.mt-touch svg {{ position: absolute; inset: 0; pointer-events: none; }}
.mt-read {{ position: absolute; top: 2px; max-width: 62%; padding: .3rem .55rem .35rem; background: rgba(20,20,20,.94); border: 1px solid {RULE}; color: {INK};
            font-size: .84rem; line-height: 1.4; pointer-events: none; z-index: 2; }}
.mt-read[hidden], .mt-back[hidden] {{ display: none; }}
.mt-read b {{ font-weight: 600; }} .mt-read div {{ display: flex; gap: .4rem; align-items: baseline; }}
.mt-read i {{ font-style: normal; font-size: .7rem; }} .mt-read em {{ font-style: normal; font-family: {NUMBERS}; margin-left: auto; padding-left: .5rem; white-space: nowrap; }}
.mt-back {{ position: absolute; right: 0; top: 0; z-index: 3; padding: .2rem .55rem; background: #141414; color: {INK}; border: 1px solid {RULE}; font: inherit; font-size: .82rem; cursor: pointer; }}
.span {{ padding: .7rem 0 .5rem; }} .span .track {{ position: relative; height: 4px; background: {RULE}; margin: 0 6px; }}
.span .track i {{ position: absolute; top: -4px; width: 12px; height: 12px; margin-left: -6px; border-radius: 50%; background: {BLUE}; }}
.span .ends {{ display: flex; justify-content: space-between; padding-top: .5rem; font-size: .84rem; color: {MUTED}; }}
[class*="st-key-market_span"] [role="radiogroup"], [class*="st-key-market_span"] [data-baseweb="button-group"] {{ flex-wrap: nowrap; width: 100%; }}
[class*="st-key-market_span"] button {{ flex: 1 1 0; min-width: 0 !important; padding: 0 !important; }} [class*="st-key-market_span"] button * {{ overflow: visible !important; }} [class*="st-key-market_span"] button p {{ font-size: .84rem; }}
.mt-sorry {{ color: {MUTED}; font-size: .9rem; }}
.mt-rows [data-open] {{ cursor: pointer; -webkit-tap-highlight-color: transparent; }}
.mt-rows tr[data-open]:hover td, .mt-rows tr.going td {{ background: #141414; }}
.mt-rows [data-open]:focus-visible {{ outline: 2px solid {BLUE}; outline-offset: -2px; }}
.mt-rows td.go, .mt-rows th.go {{ width: 1rem; padding-left: .45rem; color: {MUTED}; font-size: 1.1rem; line-height: 1; }}
.mt-rows .tag {{ display: inline-block; border: 1px solid {RULE}; color: {INK}; padding: .1rem .55rem .15rem; margin: .2rem .35rem .1rem 0; font-size: .84rem; white-space: nowrap; }}
.mt-rows .tag::after {{ content: "›"; color: {MUTED}; margin-left: .35rem; }} .mt-rows .tag:hover, .mt-rows .tag.going {{ background: #1C1C1C; }}
.mt-rows td.bar {{ width: 45%; }} .mt-rows .track {{ display: block; position: relative; height: .8rem; }}
.mt-rows .track i {{ position: absolute; top: 0; bottom: 0; }} .mt-rows .track u {{ position: absolute; top: -2px; bottom: -2px; width: 1px; background: {RULE}; }}
[data-testid="stSidebarNavItems"] [data-testid="stSidebarNavLink"] p {{ font-size: 1.02rem; }}
[data-testid="stSidebarNavItems"] > div {{ border-top: 1px solid {RULE}; margin-top: .8rem; padding-top: .5rem; }}
[data-testid="stNavSectionHeader"] {{ padding-top: .2rem !important; padding-bottom: .2rem !important; }}
[data-testid="stNavSectionHeader"] p {{ font-size: 1.3rem !important; font-weight: 600 !important; color: {AMBER} !important; line-height: 1.3; }}
[data-testid="stSidebarNavItems"] > div [data-testid="stSidebarNavLink"] {{ margin-left: .9rem; }}
[data-testid="stSidebarNavItems"] > div [data-testid="stSidebarNavLink"] p {{ font-size: .95rem; color: #C4C4C4; }}
[data-testid="stTopNavSection"] p {{ font-size: 1.08rem !important; font-weight: 600 !important; color: {AMBER} !important; }}
[data-testid="stTopNavDropdownLink"] p {{ font-size: .95rem; }}
@media (max-width: 640px) {{ .mt-rows tr[data-open] td {{ padding-top: .42rem; padding-bottom: .42rem; }} }}
.heads, [class*="st-key-rows"] button p {{ display: grid !important; column-gap: .6rem; align-items: center; width: 100%; }}
[class*="st-key-rows1"] .heads, [class*="st-key-rows1"] button p {{ grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); }}
[class*="st-key-rows3"] .heads, [class*="st-key-rows3"] button p {{ grid-template-columns: minmax(0, 1.5fr) minmax(0, .9fr) minmax(0, 1.05fr) minmax(0, 1fr); }}
.heads {{ color: {MUTED}; font-size: .82rem; border-bottom: 1px solid {RULE}; padding: .15rem 1.1rem .25rem 0; }}
.heads span:not(:first-child), [class*="st-key-rows"] button p > :not(:first-child) {{ text-align: right; }}
[class*="st-key-rows"] button {{ width: 100%; min-height: 2.6rem; padding: .3rem 1.1rem .3rem 0 !important; border: 0 !important; border-bottom: 1px solid {LINE} !important; position: relative; }}
[class*="st-key-rows"] button > div, [class*="st-key-rows"] button > div > span, [class*="st-key-rows"] button [data-testid="stMarkdownContainer"] {{ width: 100%; }}
[class*="st-key-rows"] button [data-testid="stMarkdownContainer"] {{ margin: 0 !important; }}
[class*="st-key-rows"] button p {{ font-size: .9rem; line-height: 1.3; margin: 0 !important; padding: 0 !important; color: {INK}; white-space: normal; }}
[class*="st-key-rows"] button p strong {{ font-weight: 500; text-align: left; overflow-wrap: anywhere; }}
[class*="st-key-rows"] button p em {{ font-style: normal; }}
[class*="st-key-rows"] button::after {{ content: "›"; position: absolute; right: .15rem; top: 50%; transform: translateY(-54%); color: {MUTED}; font-size: 1.2rem; }}
[class*="st-key-rows"] button:hover {{ background: #141414 !important; }}
@media (max-width: 640px) {{
  [data-testid="stMainBlockContainer"].block-container {{ padding: 4rem 1rem 3rem; }}
  .t td, .t th {{ padding-left: .55rem; }}
  .mast span {{ text-align: right; }}
  .wide .t td.l:first-child {{ min-width: 6.4rem; }}
  .hide {{ display: none; }}
}}
</style>"""


BROWSER = Path(__file__).with_name("browser")
_chart = st.components.v2.component("touch_chart", js=(BROWSER / "chart.js").read_text(encoding="utf-8"), isolate_styles=False)
_rows = st.components.v2.component("market_rows", js=(BROWSER / "rows.js").read_text(encoding="utf-8"), isolate_styles=False)


def style():
    st.markdown(CSS, unsafe_allow_html=True)


def html(text: str):
    """Our own HTML. The wrapper stops Streamlit pulling the next block up over it."""
    st.markdown(f"<div class='x'>{text}</div>", unsafe_allow_html=True)


# ── Words ──────────────────────────────────────────────────────────────────

def page(title: str, right: str = ""):
    """The line at the top of every page."""
    html(f"<div class='mast'><h1>{escape(title)}</h1><span>{escape(right)}</span></div>")


def read(text: str):
    """One or two plain sentences saying what the page shows today."""
    html(f"<p class='read'>{escape(text)}</p>")


def section(title: str, note: str = ""):
    """A heading. The note says what is measured, and in what units."""
    html(f"<div class='sec'><h2>{escape(title)}</h2>" + (f"<p>{escape(note)}</p>" if note else "") + "</div>")


def source(text: str):
    html(f"<p class='src'>{escape(text)}</p>")


def result(word: str, text: str, tone: str = ""):
    """What just happened, with one coloured word at the front."""
    html(f"<div class='result'><b class='{tone}'>{escape(word)}</b> {escape(text)}</div>")


def title(name: str, what: str, price: str, change: str, colour: str = ""):
    """The top of one market's page."""
    html(f"<div class='title'><div><h2>{escape(name)}</h2><p>{escape(what)}</p></div><div class='r'><b>{escape(price)}</b><p class='{colour}'>{escape(change)}</p></div></div>")


def estimate(guess: dict | None, price):
    """A guess at the price since the last real one. Always amber, always says what it is, and never looks like the real price."""
    if not guess:
        return
    clock = lambda at: f"{at.tz_convert('Europe/London'):%H:%M}"
    html(f"<div class='guess'><b>Estimate {escape(price(guess['price']))}</b><span>Not a real price. The last real one was {escape(price(guess['real']))} at {clock(guess['since'])}. "
         f"Its matching fund has moved {guess['change']:+.2f}% since, up to {clock(guess['at'])}. Over the last two weeks, 4 in 5 estimates like this were within {max(guess['within'], .01):.2f}%.</span></div>")


def verdict(word: str, text: str, colour: str = "", sure: bool = True):
    """The answer at the top of a market's page. The edge is amber when something doesn't agree with it."""
    html(f"<div class='verdict {colour if sure else 'doubt'}'><b class='{colour}'>{escape(word)}</b><span>{escape(text)}</span></div>")


def checks(items: list[tuple[str, str, str, str]]):
    """Questions with a coloured answer: (question, answer, why, tone)."""
    html("".join(f"<div class='check'><div><span>{escape(q)}</span><b class='{colour}'>{escape(a)}</b></div><p>{escape(why)}</p></div>" for q, a, why, colour in items))


def row_heads(names: list[str]):
    html("<div class='heads'>" + "".join(f"<span>{escape(n)}</span>" for n in names) + "</div>")


def plain(text: str) -> str:
    """Text for a button, where Streamlit would otherwise read some characters as formatting."""
    return "".join(f"\\{c}" if c in "\\`*_{}[]()#+-.!|<>~$:^=&" else c for c in " ".join(str(text).split()))


def tone(x) -> str:
    return "" if pd.isna(x) or x == 0 else "up" if x > 0 else "down"


def money(x: float) -> str:
    """Pounds, to the nearest pound."""
    return f"{'-' if x < -0.5 else ''}£{abs(x):,.0f}"


def short(x: float) -> str:
    """Pounds, for tables: £950, £84k, £1.2m."""
    size, sign = abs(x), "-" if x <= -0.5 else ""
    return f"{sign}£{size / 1e6:.1f}m" if size >= 999_500 else f"{sign}£{size / 1e3:.0f}k" if size >= 9_950 \
        else f"{sign}£{size / 1e3:.1f}k" if size >= 1000 else f"{sign}£{size:.0f}"


# ── Tables ─────────────────────────────────────────────────────────────────

def _table(rows: list[dict], left: tuple = (), tones: tuple = (), hide: tuple = (), total: bool = False, opens: list[str] | None = None) -> str:
    columns = list(rows[0])
    words = {columns[0], *left}

    def cls(c, *extra):
        return " ".join([*("l" if c in words else "n",), *(["hide"] if c in hide else []), *[e for e in extra if e]])

    head = "".join(f"<th class='{cls(c)}'>{escape(c)}</th>" for c in columns) + ("<th class='go'></th>" if opens else "")
    body = ""
    for k, row in enumerate(rows):
        cells = ""
        for c in columns:
            text, number = row[c] if isinstance(row[c], tuple) else (row[c], np.nan)
            cells += f"<td class='{cls(c, tone(number) if c in tones else '')}'>{escape(str(text))}</td>"
        if opens:
            cells += f"<td class='go'>{'›' if opens[k] else ''}</td>"
        body += f"<tr class='{'total' if total and k == len(rows) - 1 else ''}'{_opens(opens[k]) if opens else ''}>{cells}</tr>"
    return f"<div class='wide'><table class='t'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def table(rows: list[dict], left: tuple = (), tones: tuple = (), hide: tuple = (), total: bool = False):
    """A plain table. The first column and any in `left` are words. The rest are figures.

    Give a figure as text, or as (text, number) to colour it by sign when its column is in
    `tones`. Columns in `hide` drop out on a phone. `total` rules off the last row.
    """
    if rows:
        html(_table(rows, left, tones, hide, total))


# ── Things you can tap ─────────────────────────────────────────────────────

ALL_RELEASES = "All releases"


def has_page(name: str) -> bool:
    return name in MARKET_PAGES or name in RATES or name in RELEASES or name == ALL_RELEASES or name in lessons.BY_NAME


def open_page(name: str):
    """Go to a market's or a yield's own page. Two names with a | between them open on one chart."""
    if "|" in name:
        both = [n for n in name.split("|") if has_page(n)]
        st.switch_page("views/compare.py", query_params={"lines": ",".join((MARKET_PAGES.get(n) or RATES[n]).slug for n in both)})
    elif name in MARKET_PAGES:
        st.switch_page("views/market.py", query_params={"name": MARKET_PAGES[name].slug})
    elif name in RATES:
        st.switch_page("views/rate.py", query_params={"name": RATES[name].slug})
    elif name in RELEASES:
        st.switch_page("views/release.py", query_params={"name": RELEASES[name].slug})
    elif name in lessons.BY_NAME:
        st.switch_page("views/concept.py", query_params={"name": lessons.BY_NAME[name].slug})
    elif name == ALL_RELEASES:
        st.switch_page("views/releases.py")


def _opens(name: str | None, label: str = "") -> str:
    """What makes one bit of our HTML tappable."""
    if not name:
        return ""
    return f" data-open='{escape(name, quote=True)}' tabindex='0' role='link' aria-label='Open {escape(label or name.replace('|', ' and '), quote=True)}'"


def tappable(text: str, key: str):
    """Our own HTML, where anything marked with _opens goes to its page. Everything from outside has to be escaped already."""
    picked = _rows(key=key, on_open_change=lambda: None, data={"html": text}).open
    if picked:
        open_page(picked)


def tap_table(rows: list[dict], opens: list[str | None], key: str, **how):
    """A table whose rows open a page. opens has a name for each row, or None for a row with nowhere to go."""
    if rows:
        tappable(_table(rows, opens=opens, **how), key)


def tap_bars(values: pd.Series, key: str, fmt: str = "+.2f", suffix: str = "", opens=lambda name: name):
    """Bars either side of zero, largest first. Tapping one opens its page."""
    values = values.dropna().sort_values(ascending=False)
    if values.empty:
        return
    low, high = min(values.min(), 0), max(values.max(), 0)
    at, body = lambda v: (v - low) / (high - low or 1) * 100, ""
    for name, v in values.items():
        to = opens(name) if has_page(opens(name)) else None
        bar = f"<i style='left:{at(min(v, 0)):.1f}%;width:{abs(at(v) - at(0)):.1f}%;background:{BLUE if v >= 0 else ORANGE}'></i>"
        body += (f"<tr{_opens(to)}><td class='l'>{escape(str(name))}</td><td class='bar'><span class='track'><u style='left:{at(0):.1f}%'></u>{bar}</span></td>"
                 f"<td class='n'>{v:{fmt}}{suffix}</td><td class='go'>{'›' if to else ''}</td></tr>")
    tappable(f"<table class='t'><tbody>{body}</tbody></table>", key)


def tags(names: list[str], key: str, before: str = ""):
    """Small buttons, each opening a page."""
    names = [n for n in names if has_page(n)]
    if names:
        tappable((f"<span class='quiet' style='font-size:.84rem;margin-right:.5rem'>{escape(before)}</span>" if before else "") + tag_html(names), key)


def tag_html(names: list[str]) -> str:
    return "".join(f"<span class='tag'{_opens(n)}>{escape(n)}</span>" for n in names)


def strip(items: list[tuple], tight: bool = False):
    """A row of figures: (label, value, note, tone). Tone is up, down or ''. tight fits four across a phone."""
    cells = ""
    for label, value, *rest in items:
        note, colour = (list(rest) + ["", ""])[:2]
        cells += (f"<div><div class='k'>{escape(str(label))}</div><div class='v {colour}'>{escape(str(value))}</div>"
                  f"<div class='n'>{escape(str(note))}</div></div>")
    html(f"<div class='strip{' tight' if tight else ''}'>{cells}</div>")


def spark(values: list[float], w: int = 92, h: int = 18) -> str:
    """A tiny line chart, with a dot on the latest value."""
    if len(values) < 2:
        return ""
    low, span = min(values), (max(values) - min(values)) or 1
    xy = [(i * (w - 4) / (len(values) - 1) + 1, h - 2 - (v - low) / span * (h - 4)) for i, v in enumerate(values)]
    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    return (f"<svg width='{w}' height='{h}' aria-hidden='true'><polyline points='{points}' fill='none' stroke='{MUTED}' "
            f"stroke-width='1.2'/><circle cx='{xy[-1][0]:.1f}' cy='{xy[-1][1]:.1f}' r='1.8' fill='{INK}'/></svg>")


def market_table(prices: pd.DataFrame, snap: pd.DataFrame, names: list[str], sources: dict, key: str = "markets"):
    """Every market on one row, grouped, with how unusual the move is. Tapping a row opens that market's page."""
    wanted, names, body, group = names, [n for n in names if n in snap.index], "", None
    marks = set()
    for n in names:
        i, d = BY_NAME[n], snap.loc[n]
        if i.group != group:
            group = i.group
            body += f"<tr class='g'><td colspan='6'>{group}</td></tr>"
        mark = f" ({d['date']:%d %b})" if d["stale"] else "†" if d["switched"] else "‡" if d["unsure"] else "*" if d["days"] > 1 else ""
        marks.add(mark)
        change, z = round(d["change"], 2) + 0.0, round(d["z"], 1) + 0.0
        bold = " style='font-weight:600'" if abs(z) >= 2 else " class='quiet'"
        body += (f"<tr{_opens(n)}><td class='l'>{escape(n)}{mark}</td><td class='n'>{d['last']:,.{i.decimals}f}</td>"
                 f"<td class='n {tone(change)}'>{change:+.2f}</td>"
                 f"<td class='n'><span{bold}>{'' if pd.isna(z) else f'{z:+.1f}'}</span></td>"
                 f"<td>{spark(prices[n].dropna().tail(63).tolist())}</td><td class='go'>›</td></tr>")
    tappable("<table class='t'><thead><tr><th class='l'></th><th>Last</th><th>Day %</th><th>Std devs</th><th>3 months</th><th class='go'></th></tr>"
             f"</thead><tbody>{body}</tbody></table>", key)
    source("Tap a market to open it. Std devs: the day's move divided by a normal day's move over the last 60. Bold is 2 or more."
           + (" * covers more than one day, because a close is missing." if "*" in marks else "")
           + (" † moved on to its next delivery month, so the day's move compares that contract with itself. Yesterday's close was a different one." if "†" in marks else "")
           + (" ‡ couldn't be checked for a change of contract, so its move may not be a real one." if "‡" in marks else "")
           + f" {' and '.join(sorted(set(sources.values())))}, delayed.")
    if gone := [n for n in wanted if n not in snap.index]:
        source(f"Not loading right now: {', '.join(gone)}.")


def span_bar(low: float, high: float, place: float, price):
    """A line from the low to the high, with a dot where the price is now. price turns a number into text."""
    if pd.isna(place):
        return
    html(f"<div class='span'><div class='track'><i style='left:{min(max(place, 0), 1):.1%}'></i></div>"
         f"<div class='ends'><span>{escape(price(low))}</span><span>{place:.0%} of the way up</span><span>{escape(price(high))}</span></div></div>")


def ladder(names: list[str], values: np.ndarray, footer: list[tuple]):
    """A risk ladder: DV01 at every point, with bars either side of zero."""
    top, body = max(np.abs(values).max(), 1), ""
    for n, v in zip(names, values):
        width, colour = abs(v) / top * 58, BLUE if v > 0 else ORANGE
        bar = f"<svg width='120' height='12' aria-hidden='true'><line x1='60' x2='60' y1='0' y2='12' stroke='{RULE}'/>"
        if abs(v) >= 1:
            bar += f"<rect x='{60 if v > 0 else 60 - width:.1f}' y='1' width='{width:.1f}' height='10' fill='{colour}'/>"
        figure = f"{v:+,.0f}" if abs(v) >= 1 else "0"
        body += (f"<tr><td class='l'>{escape(n)}</td><td>{bar}</svg></td>"
                 f"<td class='n{'' if abs(v) >= 1 else ' quiet'}'>{figure}</td></tr>")
    for label, text in footer:
        body += f"<tr><td class='l' colspan='2'>{escape(label)}</td><td class='n'>{escape(text)}</td></tr>"
    html("<table class='t'><thead><tr><th class='l'></th><th></th><th>£ per bp</th></tr></thead>"
         f"<tbody>{body}</tbody></table>")


# ── Charts ─────────────────────────────────────────────────────────────────

def chart(fig: go.Figure, height: int = 300, legend: bool = True, key: str | None = None, hover="x unified",
          grid: bool = True, right: int = 8, x: str = "", heads: list[str] | None = None):
    """Every chart in the app goes through here, so they all read and zoom the same way. browser/chart.js does that part.

    hover="closest" reads the nearest dot, for scatters. x says how to word a numbered x-axis, like "Day {}".
    heads names each point instead, for a chart whose x-axis just counts 0, 1, 2.
    """
    fig.update_layout(
        height=height, margin=dict(l=4, r=right, t=26 if legend else 8, b=4), showlegend=legend,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=MUTED, size=13, family=BODY),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, font=dict(color=INK)))
    fig.update_xaxes(showgrid=False, linecolor=RULE, zeroline=False, automargin=True, title_font_size=13)
    fig.update_yaxes(showgrid=grid, gridcolor=LINE, zerolinecolor=RULE, automargin=True, title_font_size=13)
    if "yaxis2" in fig.layout:                                # one set of grid lines is enough
        fig.update_layout(yaxis2_showgrid=False)
    _chart(key=key, height=height, data={"fig": fig.to_json(), "height": height, "read": "near" if hover == "closest" else "x", "x": x, "heads": heads})


def lines(frame: pd.DataFrame, colours=None, fmt: str = ".2f", suffix: str = "") -> go.Figure:
    fig = go.Figure()
    for name, colour in zip(frame.columns, colours or SERIES):
        fig.add_scatter(x=frame.index, y=frame[name], name=str(name), mode="lines", line=dict(color=colour, width=1.8),
                        hovertemplate=f"%{{y:{fmt}}}{suffix}")
    return fig


def own_dates(got: dict[str, pd.Series], fmt: str = ".2f", suffix: str = "") -> go.Figure:
    """Lines that each keep their own dates, so one that's published late doesn't cut the others short."""
    fig = go.Figure()
    for (name, s), colour in zip(got.items(), SERIES):
        fig.add_scatter(x=s.index, y=s, name=name, mode="lines", line=dict(color=colour, width=1.8), hovertemplate=f"%{{y:{fmt}}}{suffix}")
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
    fig.update_xaxes(range=[low - 1.6 * pad * (low < 0), high + pad], showticklabels=False, linewidth=0)
    fig.update_layout(bargap=0.4)
    fig.add_vline(x=0, line=dict(color=RULE, width=1))
    chart(fig, height or 30 + 26 * len(values), legend=False, key=key, grid=False)


def year_bars(values: pd.Series, key: str, height: int = 220, fmt: str = "+.1f", suffix: str = "%"):
    """One bar a year, blue for up and orange for down."""
    fig = go.Figure(go.Bar(x=[str(y) for y in values.index], y=values, marker_color=[BLUE if v >= 0 else ORANGE for v in values], hovertemplate=f"%{{y:{fmt}}}{suffix}<extra></extra>"))
    fig.update_xaxes(type="category", tickangle=0, tickvals=[str(y) for y in values.index], ticktext=[f"’{y % 100:02d}" for y in values.index])
    fig.update_layout(bargap=0.35)
    fig.add_hline(y=0, line=dict(color=RULE, width=1))
    chart(fig, height, legend=False, key=key)


def risk_and_return(points: dict[str, dict], joined: bool, key: str):
    """Each rule as a dot: risk across, average P&L up. Up and to the left is better."""
    x, y = ([r[k] / 1000 for r in points.values()] for k in ("std", "mean"))
    span_x, span_y = (max(max(v) - min(v), 20) for v in (x, y))
    places = []
    for k in range(len(x)):      # a label goes under its dot if the one above is taken
        taken = any(places[j] == "top center" and abs(x[k] - x[j]) < .14 * span_x and abs(y[k] - y[j]) < .12 * span_y
                    for j in range(k))
        crosses_zero = -.12 * span_y < y[k] < 0
        places.append("bottom center" if taken or crosses_zero else "top center")
    fig = go.Figure(go.Scatter(
        x=x, y=y, mode="lines+markers+text" if joined else "markers+text", text=list(points), textposition=places,
        textfont=dict(color=INK), marker=dict(color=BLUE, size=10), line=dict(color=RULE, width=1), cliponaxis=False,
        hovertemplate="%{text}<br>Average £%{y:.0f}k a week<br>Risk £%{x:.0f}k<extra></extra>"))
    fig.update_xaxes(title="Risk: standard deviation of a week's P&L, £k", range=[min(x) - .2 * span_x, max(x) + .2 * span_x])
    fig.update_yaxes(title="Average week, £k", range=[min(min(y) - .2 * span_y, 0), max(max(y) + .18 * span_y, 0)])
    fig.add_hline(y=0, line=dict(color=RULE, width=1))
    chart(fig, 340, legend=False, key=key, hover="closest")


def sonia_forwards(forwards: pd.DataFrame, sonia: pd.Series, height: int, key: str):
    """What swaps price for SONIA over the next five years, now and at the start of the month."""
    fig = go.Figure()
    for row, colour, dash in ((0, MUTED, "dot"), (-1, BLUE, "solid")):
        curve = forwards.iloc[row].dropna()
        fig.add_scatter(x=curve.index, y=curve, name=f"{forwards.index[row]:%d %b}", mode="lines",
                        line=dict(color=colour, width=1.8, dash=dash), hovertemplate="%{y:.2f}%")
    if len(sonia):
        fig.add_hline(y=sonia.iloc[-1], line=dict(color=ORANGE, width=2.5), annotation_position="top right",
                      annotation=dict(text=f"SONIA now, {sonia.iloc[-1]:.2f}%", font=dict(color=INK)))
    fig.update_xaxes(title="Time from now", tickvals=[1, 12, 24, 36, 48, 60], ticktext=["1m", "1y", "2y", "3y", "4y", "5y"])
    # Leave at least half a point above and below, so SONIA today sits inside the chart and not on its edge.
    shown = pd.concat([forwards.iloc[[0, -1]].stack(), sonia.iloc[-1:]])
    fig.update_yaxes(range=[math.floor(2 * shown.min() - 1) / 2, math.ceil(2 * shown.max() + 1) / 2], dtick=0.5, tickformat=".1f")
    chart(fig, height, key=key, x="{} months from now")


def sonia_forwards_note(forwards: pd.DataFrame) -> str:
    """The date the forwards are from, and a warning once they are more than three working days old."""
    day, old = forwards.index[-1], feeds.business_days_old(forwards)
    return f"Bank of England. Prices as of {day.day} {day:%B}." + (
        f" That's {old} working days old, because the Bank hasn't published anything newer." if old > 3 else "")


def correlation(frame: pd.DataFrame, key: str):
    fig = go.Figure(go.Heatmap(
        z=frame.values, x=frame.columns, y=frame.index, colorscale=DIVERGING, zmin=-1, zmax=1, xgap=1, ygap=1,
        text=frame.round(2).values, texttemplate="%{text:.2f}", textfont=dict(color=INK), showscale=False,
        hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    chart(fig, 50 + 32 * len(frame), legend=False, key=key, hover="closest", grid=False)


def strongest(table: pd.DataFrame, key: str):
    """The closest links in a correlation table. Tapping one overlays the two."""
    found = compare.pairs(table)
    tap_table([{"Strongest links": f"{a} and {b}", "": f"{r:+.2f}", "They move": compare.words(r)} for a, b, r in found], [f"{a}|{b}" for a, b, _ in found], key=key, left=("They move",))
    source("Tap a pair to see both on one chart.")


# ── AI ─────────────────────────────────────────────────────────────────────

def commentary(label: str, prompt: str, key: str, max_tokens: int = 450):
    """A button that sends one prompt to the AI and shows the reply."""
    if st.button(label, key=f"{key}_btn", disabled=not ai.ready(),
                 help=None if ai.ready() else "No AI key is set, so this is off."):
        with st.spinner("Writing"):
            try:
                st.session_state[key] = ai.ask(prompt, max_tokens)
            except ai.Unavailable as e:
                st.session_state.pop(key, None)
                st.warning(str(e))
    if st.session_state.get(key):
        st.markdown(st.session_state[key].replace("$", "\\$"))
        source("Written by AI. Check it before you use it.")
