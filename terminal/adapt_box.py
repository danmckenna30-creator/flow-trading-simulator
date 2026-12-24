"""The box at the bottom of each test page: type a change, see it next to the original, and run it from today."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from algo_lab import adapt, adapt_run, lab

from . import ai, live, store, ui

S = st.session_state
MOST = 20           # versions running at once


def _save(key: str) -> bool:
    if not S.get("username") or store.save_user(S["username"], key, S[key]):
        return True
    st.warning("That didn't save to your account, so it'll be gone when you close this page.")
    return False


def _tapped(idea: str):
    if S.get(f"adapt_tap_{idea}"):
        S[f"adapt_text_{idea}"] = S[f"adapt_run_{idea}"] = S[f"adapt_tap_{idea}"]
        S[f"adapt_ai_{idea}"] = None


def show(idea: str):
    """The whole box. idea is one of the five in adapt.ORIGINAL."""
    ui.section("What if we changed it?", "Type a change in your own words, and see whether it would have done better or worse, and why")
    with st.form(f"adapt_form_{idea}", border=False):
        text = st.text_input("Why don't we...", key=f"adapt_text_{idea}", max_chars=300, placeholder=adapt.CHANGE[idea][0])
        if st.form_submit_button("Test the change", type="primary"):
            S[f"adapt_run_{idea}"], S[f"adapt_ai_{idea}"] = text, None
    st.pills("Or tap one", adapt.CHANGE[idea], key=f"adapt_tap_{idea}", on_change=_tapped, args=(idea,))
    with st.expander("What you can change"):
        ui.table([{"": a, "Say things like": b} for a, b in adapt.BLOCKS[idea]], left=("Say things like",))
        ui.source("Join a few together with \"and\".")
    if text := S.get(f"adapt_run_{idea}"):
        _answer(idea, text)
    running(idea)


def _answer(idea: str, text: str):
    reading = S.get(f"adapt_ai_{idea}") or adapt.read(idea, text)
    version = reading.version
    if not version:
        ui.result("I can't test that yet.", " ".join(reading.problems))
        if ai.ready() and not S.get(f"adapt_ai_{idea}") and st.button("Let the AI have a go at reading it", key=f"adapt_ask_{idea}"):
            try:
                with st.spinner("Reading"):
                    S[f"adapt_ai_{idea}"] = adapt.from_ai(idea, ai.ask(adapt.ai_prompt(idea, text), 500, as_json=True))
                st.rerun()
            except ai.Unavailable as e:
                st.warning(str(e))
        return
    ui.section("What's different")
    ui.table(adapt.changed(version), left=("Original", "Yours"))
    ui.source(" ".join([*reading.assumed, "The AI read this one, so check it's what you meant." if S.get(f"adapt_ai_{idea}") else "Not what you meant? Reword it above."]))
    c = live.adapted(version.key)
    if "missing" in c:
        return ui.read(f"Prices for {c['missing']} didn't load. Try again in a few minutes.")
    many = adapt_run.many(idea)
    if not c["enough"]:
        return ui.read(f"That only leaves {c['trades']} {many}, against {c['before']} in the original. That's too few to say anything.")
    _compare(version, c, _count(version, c), many)


def _count(version: adapt.Version, c: dict) -> int:
    """How many versions have been tried, by us and by you. The nearby ones in the chart count, because you've seen them too."""
    log = S.setdefault("adapt_log", {}).setdefault(version.idea, [])
    if version.key not in [x["key"] for x in log]:
        log.append({"key": version.key, "seen": len(c["near"]["values"]) if c["near"] else 1})
        _save("adapt_log")
    return lab.IDEAS[version.idea].tried + sum(x["seen"] for x in log)


def _together(lines: dict) -> pd.DataFrame:
    """Several running totals on one set of dates. A line stops where it stops."""
    frame = pd.DataFrame({k: x.groupby(level=0).last() for k, x in lines.items()}).sort_index()
    return frame.ffill().where(frame.bfill().notna())


def _compare(version: adapt.Version, c: dict, tries: int, many: str):
    idea, unit, one = version.idea, adapt_run.UNITS[version.idea], lab.IDEAS[version.idea].trade
    new, old = lab.judge(c["new"], tries, c["costs"]), lab.judge(c["old"], lab.IDEAS[idea].tried)
    verdict, mood, reasons = adapt_run.why(version, c, new, old)
    ui.section("Would it have been better?")
    ui.result(verdict, f"It made {new['average']:+.2f}{unit} {adapt_run.a(one)} after costs, against {old['average']:+.2f}{unit} for the original.", mood)
    if reasons:
        ui.read(" ".join(reasons))
    ui.chart(ui.lines(_together({"Yours": new["total"], "Original": old["total"]}), [ui.BLUE, ui.MUTED], fmt=".1f", suffix=unit), 280, key=f"adapt_total_{idea}")
    note = f"Profit added up after costs, {unit}, with the same amount in every {one}."
    if (new["average"] - old["average"]) * (new["total"].iloc[-1] - old["total"].iloc[-1]) < 0:
        note += f" Yours {'made more' if new['average'] > old['average'] else 'made less'} each time but has {'fewer' if new['trades'] < old['trades'] else 'more'} {many}, " \
                f"so its line ends {'lower' if new['average'] > old['average'] else 'higher'}."
    ui.source(note)
    ui.table([{"": what, "Original": before, "Yours": after} for what, before, after in (
        (f"Average {one}", (f"{old['average']:+.2f}{unit}", old["average"]), (f"{new['average']:+.2f}{unit}", new["average"])),
        ("Before costs", (f"{old['gross']:+.2f}{unit}", old["gross"]), (f"{new['gross']:+.2f}{unit}", new["gross"])),
        ("Made money", f"{old['won']:.0%}", f"{new['won']:.0%}"), ("Worst run, losses added up", f"{old['worst_fall']:.0f}{unit}", f"{new['worst_fall']:.0f}{unit}"),
        (many.capitalize(), f"{old['trades']:,}", f"{new['trades']:,}"))], tones=("Original", "Yours"))

    ui.section("Why it would or wouldn't work", "Things a good idea should do, checked for both")
    first = {x["check"]: x["ok"] for x in adapt_run.checks(adapt.Version(idea), old, c["old"])}
    mark = lambda ok: ("-", 0) if ok is None else ("Yes", 1) if ok else ("No", -1)
    ui.table([{"Check": x["check"], "Original": mark(first.get(x["check"])), "Yours": mark(x["ok"]), "Why": x["why"]} for x in adapt_run.checks(version, new, c["new"])],
             left=("Why",), tones=("Original", "Yours"), hide=("Original",))
    ours = lab.IDEAS[idea].tried
    ui.source(f"{ours} versions were tried before this box existed, and you've now seen {tries - ours} more. The more you see, the easier it is for one to look good "
              "by luck, so the luck check keeps getting harder.")

    ui.section("Is it the idea, or just luck?", f"What {len(c['new'].random)} random versions made {adapt_run.a(one)}, {unit}, before costs. "
               + ("The same trades at the wrong times" if idea == "Trend" else f"Same number of {many}, picked at random"))
    count, edge = np.histogram(c["new"].random, bins=30)
    fig = go.Figure(go.Bar(x=(edge[1:] + edge[:-1]) / 2, y=count, width=np.diff(edge), marker=dict(color=ui.RULE, line=dict(color="#000", width=1)),
                           hovertemplate="%{y} versions<extra></extra>"))
    fig.update_yaxes(range=[0, count.max() * 1.25], title="Versions")
    fig.add_vline(x=new["gross"], line=dict(color=ui.BLUE, width=2))
    left = new["gross"] > (c["new"].random.min() + c["new"].random.max()) / 2
    fig.add_annotation(x=new["gross"], y=1, yref="paper", yanchor="top", text=f"Yours, {new['gross']:+.2f}{unit}", showarrow=False, xanchor="right" if left else "left",
                       xshift=-6 if left else 6, font=dict(color=ui.INK))
    ui.chart(fig, 220, legend=False, key=f"adapt_random_{idea}", hover="closest")
    ui.source(f"Yours beats {new['beats']:.0%} of them. A real edge should be out on the right, past nearly all of them.")

    if near := c["near"]:
        ui.section("Does it need that exact number?", f"Average {one} after costs, {unit}, with \"{near['what'].lower()}\" set a bit lower and higher")
        names = [_number(near["what"], n) for n, _ in near["values"]]
        fig = go.Figure(go.Bar(x=names, y=[v for _, v in near["values"]], marker_color=[ui.BLUE if n == near["now"] else ui.RULE for n, _ in near["values"]],
                               text=[f"{v:+.2f}" for _, v in near["values"]], textposition="outside", textfont=dict(color=ui.INK), cliponaxis=False, hoverinfo="skip"))
        fig.update_xaxes(type="category")
        low, high = min(0, *(v for _, v in near["values"])), max(0, *(v for _, v in near["values"]))
        fig.update_yaxes(range=[low - 0.2 * (high - low), high + 0.2 * (high - low)])
        fig.add_hline(y=0, line=dict(color=ui.RULE, width=1))
        fig.update_layout(bargap=0.35)
        ui.chart(fig, 230, legend=False, key=f"adapt_near_{idea}", hover=False, grid=False)
        ui.source("Yours is blue. Something real should work about as well just either side. One tall bar on its own is usually luck.")
    ui.source(_notes(version, c))
    _forward(version, c, new, many)


def _number(what: str, n: float) -> str:
    return f"{n:.0%}" if what.startswith("Money") else f"{n:g}"


def _notes(version: adapt.Version, c: dict) -> str:
    t, bits = c["new"].trades, []
    bits.append(f"Yours runs from {t.index[0]:%B %Y} to {t.index[-1]:%B %Y}.")
    if version["only"] or version["skip"]:
        bits.append("Prices in a condition are read the evening before getting in, and the random versions have to meet the same conditions.")
    if version["stop"] or version["target"]:
        bits.append("The price is only checked at each close, and it gets out at the next one.")
    if version.idea == "Trend" and version["market"] not in (adapt.GILTS,):
        bits.append("Share prices leave out dividends, which would help just holding. Later years stay sealed, because this market hasn't been tested before."
                    if version["market"] in ("S&P 500", "Nasdaq", "small US shares", "FTSE 100") else "Later years stay sealed, because this market hasn't been tested before.")
    elif version.idea in adapt.SEALED:
        bits.append(adapt.SEALED[version.idea])
    if version.idea in ("Levels", "Momentum"):
        bits.append("Prices are loaded fresh from Yahoo, so the original can be slightly different from the figures at the top of the page.")
    return " ".join(bits)


# ── Going forward ──────────────────────────────────────────────────────────

def start(idea: str, key: str, says: str, unit: str):
    """Freeze a version today. Only trades that start after today will count."""
    today = str(pd.Timestamp.now(tz="Europe/London").date())
    S.setdefault("running", []).append({"idea": idea, "key": key, "says": says, "unit": unit, "since": today})
    if not _save("running"):
        S["running"].pop()


def button(idea: str, key: str, says: str, unit: str) -> None:
    """Run it from today, or say why not."""
    if any(x["idea"] == idea and x["key"] == key for x in S.get("running", [])):
        ui.read("This one's already running. It's in the table below.")
    elif not S.get("username"):
        ui.read("Sign in to run this from today. It has to be saved to your account so it's still here in a few months.")
    elif len(S.get("running", [])) >= MOST:
        ui.read(f"You've got {MOST} running already, which is the most it can follow.")
    else:
        st.button("Run it from today", on_click=start, args=(idea, key, says, unit), key=f"adapt_start_{idea}")


def _forward(version: adapt.Version, c: dict, new: dict, many: str):
    ui.section("Test it going forward", "On prices that haven't happened yet, which is the one test you can't fit to the past")
    if version.idea == "Auctions" and version["market"] == adapt.GILTS:
        return ui.read("There's no live list of gilt auctions here, so this one can't be followed.")
    w = adapt_run.wait(new, c["new"].trades, c["costs"])
    pace = "This one is always running, so every month counts as one result. " if version.idea == "Trend" else f"This makes about {max(round(w['a_year']), 1)} {many if round(w['a_year']) > 1 else lab.IDEAS[version.idea].trade} a year. "
    if not w["years"]:
        ui.read(pace + "It lost money on the old data, so there's no reason to expect better, but running it is a fair way to check.")
    else:
        years = w["years"]
        ui.read(pace + f"If it's really as good as it looks, it would take {'under a year' if years < 1 else f'about {years:.0f} years' if years < 60 else 'more than 60 years'} "
                "to be fairly sure. " + ("So this is worth watching." if years < 6 else "So a few good months won't prove it."))
    button(version.idea, version.key, adapt.says(version), adapt_run.UNITS[version.idea])


def running(idea: str | None = None):
    """Every version you've set going, or only the ones for one test."""
    mine = [x for x in S.get("running", []) if idea in (None, x["idea"])]
    if not mine:
        return
    ui.section("Your versions, from the day you made them", "Profit so far after costs, on trades that started after that day. Practice money")
    rows, lines = [], {}
    for x in mine:
        try:
            r = live.followed(x["idea"], x["key"], x["since"])
        except (ValueError, KeyError, TypeError):
            r = {}
        since, unit = pd.Timestamp(x["since"]), x["unit"]
        row = {"Version": x["says"] if idea or x["idea"] == "Typed" else f"{x['idea']}. {x['says']}", "Since": f"{since.day} {since:%b %Y}"}
        for name, label in (("yours", "Yours"), ("original", "Original")):
            s = r.get(name)
            count = s["closed"] + s["open"] if s else 0
            if name == "yours":
                row["Trades"] = f"{count}" if s else "-"
                if s and len(s["line"]) > 1:
                    lines[f"{len(rows) + 1}. {x['says'][:40]}"] = s["line"]
            row[label] = (f"{s['profit']:+.2f}{unit}", s["profit"]) if count else "-"
        rows.append(row)
    ui.table(rows, tones=("Yours", "Original"), hide=("Trades",))
    if lines:
        ui.chart(ui.lines(_together(lines), fmt=".2f"), 240, key=f"adapt_running_{idea}")
    ui.source("A dash means no trades yet. Open trades count at the last price. Prices come out a day late, so new trades show up the day after.")
