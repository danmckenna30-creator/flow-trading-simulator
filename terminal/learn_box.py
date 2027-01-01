"""The Concepts page and each lesson's own page, and saving how you're getting on."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from algo_lab import paper

from . import learning, lessons, live, store, ui

S = st.session_state


def today() -> pd.Timestamp:
    return pd.Timestamp.now(tz="Europe/London").tz_localize(None).normalize()


def state() -> dict:
    if "learn_ready" not in S or S.get("learn_for") != S.get("username"):           # signing in swaps in what was saved
        S["learn"], S["learn_ready"], S["learn_for"] = learning.tidy(S.get("learn")), True, S.get("username")
    return S["learn"]


def save():
    """Keeps the lists short, because each account has one box in the sheet."""
    x = state()
    for k in ("maths", "moves"):
        x[k] = x[k][-learning.KEEP:]
    if S.get("username") and not store.save_user(S["username"], "learn", x):
        st.warning("That didn't save to your account. It'll still count until you close this page.")


def liked() -> dict:
    """What you trade most, from the Trading account and Trade ideas."""
    accounts = [S.get("paper"), *(S.get("paper_past") or [])]
    tickers = {n: t for a in accounts if a for n, t in paper.tickers(a).items()} | paper.MARKETS
    return learning.tastes([a for a in accounts if isinstance(a, dict)], S.get("trade_ideas") or [], paper.kind_of, tickers.get)


@st.cache_data(ttl=1800, show_spinner=False)
def _numbers(market: str) -> lessons.Now:
    now = lessons.Now(market=market)
    try:
        uk = live.rates()[0].dropna()
        now.uk, now.uk_day = uk.iloc[-1].to_dict(), f"{uk.index[-1].day} {uk.index[-1]:%B}"
    except Exception:
        pass
    try:
        now.closes, now.shares, vix = live.line(market), live.line("S&P 500"), live.line("VIX")
        now.vix = float(vix.iloc[-1]) if len(vix) else None
    except Exception:
        pass
    return now


# ── Concepts ──

def concepts():
    mine, on = state(), today()
    ui.page("Concepts", "Short quant lessons")
    ui.read(learning.summary(mine, on))
    if not S.get("username"):
        ui.source("Sign in to keep your progress. As a guest it lasts until you close the page.")
    known()
    if nxt := learning.suggest(mine, liked(), on):
        x, why = nxt
        ui.section(f"Next: {x.name}", x.asks)
        ui.read(why)
        if st.button(f"Start {x.name}", type="primary", key="next_lesson"):
            ui.open_page(x.name)
    else:
        ui.section("You've been through all of them")
        ui.read("They'll keep coming back in the test, so you don't lose them.")
    for topic in lessons.TOPICS:
        ui.section(topic)
        group = [x for x in lessons.LESSONS if x.topic == topic]
        ui.tap_table([{"Lesson": x.name, "The question": x.asks, "You": learning.words(mine, x.slug)} for x in group], [x.name for x in group], key=f"topic_{lessons.TOPICS.index(topic)}",
                     left=("The question", "You"), hide=("The question",))


def known():
    """Tick what you know. It's tested soon after, so there's no harm in guessing."""
    mine = state()
    with st.expander("Tick what you already know", expanded=not mine["ticked"] and not mine["level"]):
        with st.form("known", border=False):
            picked = []
            for topic in lessons.TOPICS:
                names = [x.name for x in lessons.LESSONS if x.topic == topic and x.slug not in mine["level"]]
                if names:
                    picked += st.pills(topic, names, selection_mode="multi", default=[n for n in names if lessons.BY_NAME[n].slug in mine["ticked"]], key=f"known_{topic}") or []
            if st.form_submit_button("Save"):
                learning.tick(mine, [lessons.BY_NAME[n].slug for n in picked] + [s for s in mine["ticked"] if s in mine["level"]])
                save()
                st.rerun()
        ui.source("Anything you tick gets tested first. If you get it wrong it goes back to learning, so it's fine to guess. Ones you've been tested on aren't listed.")


# ── One lesson ──

def figure(p: lessons.Picture) -> go.Figure:
    fig = go.Figure()
    if p.bars:
        fig.add_bar(x=list(p.bars), y=list(p.bars.values()), marker_color=[ui.BLUE if v >= 0 else ui.ORANGE for v in p.bars.values()], width=.5, hovertemplate=f"%{{y:{p.fmt}}}{p.unit}<extra></extra>")
    for k, (name, x, y, style) in enumerate(p.lines):
        look = dict(mode="markers", marker=dict(color=ui.SERIES[k], size=3, opacity=.5)) if style == "dots" else dict(mode="lines", line=dict(color=ui.SERIES[k], width=1.8, dash="dash" if style == "dash" else "solid"))
        fig.add_scatter(x=np.asarray(x, float), y=np.asarray(y, float), name=name, hovertemplate=f"%{{y:{p.fmt}}}{p.unit}", **look)
    if p.at is not None:
        fig.add_vline(x=p.at, line=dict(color=ui.INK, width=1, dash="dot"))
    fig.update_xaxes(title=p.x or None, type="category" if p.bars else "linear")
    fig.update_yaxes(title=p.y or None, ticksuffix=p.unit, zeroline=True, zerolinecolor=ui.RULE)
    return fig


def lesson(x: lessons.Lesson):
    mine = state()
    ui.title(x.name, x.topic, "", learning.words(mine, x.slug))
    ui.section(x.asks)
    missing = [lessons.BY_SLUG[n].name for n in x.needs if learning.level(mine, n) == 0]
    if missing:
        ui.tags(missing, key="needs", before="Easier after")
    for line in x.idea:
        ui.read(line)
    ui.source(x.rule)

    ui.section("Play with it")
    spot = st.container()
    cols, values = st.columns(len(x.sliders)), {}
    for c, s in zip(cols, x.sliders):
        whole = all(float(v).is_integer() for v in (s.low, s.high, s.start, s.step))
        cast = int if whole else float
        values[s.key] = c.slider(s.label, cast(s.low), cast(s.high), cast(s.start), cast(s.step), format=f"{'%d' if whole else '%.1f' if float(s.step * 10).is_integer() else '%.2f'}{'%%' if s.unit == '%' else s.unit}", key=f"{x.slug}_{s.key}")
    p = x.draw(values)
    with spot:
        ui.read(p.says)
        ui.chart(figure(p), 280, legend=len(p.lines) > 1, key="lesson_picture")

    if x.example and (says := x.example(_numbers(liked()["market"] or "S&P 500"))):
        ui.section("With today's numbers")
        ui.read(says)
    ui.section("Use it")
    ui.read(x.use.say)
    if st.button(f"Open {x.use.button}", key="use_it"):
        market = ui.MARKET_PAGES[liked()["market"] or "S&P 500"].slug
        st.switch_page(x.use.page, query_params={k: v.replace("{market}", market) for k, v in x.use.query} or None)
    check(x)


def check(x: lessons.Lesson):
    """Three questions and a sum. Three right out of four moves it up."""
    ui.section("Check it", "Three out of four moves you up a level")
    key = f"check_{x.slug}"
    if key not in S:
        rng = np.random.default_rng()
        S[key] = {"n": int(rng.integers(1e9)), "done": None}
    now, rng = S[key], np.random.default_rng(S[key]["n"])
    options, total = [learning.shuffled(q, rng) for q in x.questions], x.sum(rng)
    with st.form(f"{key}_{now['n']}", border=False):
        answers = [st.radio(ui.plain(q.ask), o, index=None, format_func=ui.plain, key=f"{key}_{now['n']}_{k}") for k, (q, o) in enumerate(zip(x.questions, options))]
        typed = st.text_input(ui.plain(total.ask), max_chars=20, key=f"{key}_{now['n']}_sum")
        if st.form_submit_button("Check", type="primary", disabled=bool(now["done"])):
            if None in answers or not typed.strip():
                st.warning("Answer all four first.")
            else:
                right = [a == q.options[0] for a, q in zip(answers, x.questions)] + [learning.marked(total, typed)]
                learning.record(state(), x.slug, sum(right) >= 3, today())
                now["done"] = right
                save()
                st.rerun()
    if now["done"]:
        ui.read(f"{sum(now['done'])} out of 4. " + ("It'll come back in the test after a gap, to make sure it's stuck." if sum(now["done"]) >= 3 else "Have another look at the sliders, and try again tomorrow."))
        for good, q in zip(now["done"], [*x.questions, total]):
            explain(good, q)
        if st.button("Try a new set", key=f"{key}_again"):
            del S[key]
            st.rerun()


def answer_of(q) -> str:
    return q.options[0] if isinstance(q, lessons.Choice) else amount(q)


def amount(q: lessons.Sum) -> str:
    x = round(q.answer, 2)
    text = f"{abs(x):,.2f}".rstrip("0").rstrip(".")
    sign = "-" if x < 0 else ""
    return f"{sign}£{text[0:]}m" if q.unit == "£m" else f"{sign}£{text}" if q.unit == "£" else f"{sign}{text}{q.unit}"


def explain(good: bool, q):
    st.markdown(f"**{'Right' if good else 'Not quite'}.** {ui.plain(q.ask)}  \n{'' if good else f'Answer: {ui.plain(answer_of(q))}. '}{ui.plain(q.why)}")
