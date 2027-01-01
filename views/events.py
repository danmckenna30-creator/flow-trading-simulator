import json
import random
from html import escape

import streamlit as st

from terminal import ai, feeds, ui

content = json.loads((feeds.DATA / "practice.json").read_text(encoding="utf-8"))
events = content["events"]
S = st.session_state
PAGE = {"Brent Crude": "Brent crude", "Natural Gas": "Natural gas", "UK gilts": "UK 10-year", "US 10Y": "US 10-year", "US 30Y": "US 30-year"}


def watch(assets):
    """What to watch. The ones with a page can be tapped."""
    names = [PAGE.get(a, a) for a in assets]
    rest = [n for n in names if not ui.has_page(n)]
    return ui.tag_html([n for n in names if ui.has_page(n)]) + (f"<span class='meta'>Also {escape(', '.join(rest))}</span>" if rest else "")


ui.page("Data releases")
ui.read("What each release measures, when it lands and how markets usually take a surprise. Then practise your reaction.")

ui.section("The usual week")
for col, (day, items) in zip(st.columns(5), content["week"].items()):
    col.markdown(f"**{day}**\n\n" + "\n".join(f"- {i}" for i in items))
ui.source("A rough pattern. US CPI and retail sales land mid-month on varying days, so check the official calendar.")

ui.section("Release guide")
countries = ["All"] + sorted({e["country"] for e in events})
country = st.segmented_control("Country", countries, default="All") or "All"
for level in ("High", "Medium", "Low"):
    group = [e for e in events if e["importance"] == level and country in ("All", e["country"])]
    if group:
        with st.expander(f"{level} impact ({len(group)})", expanded=level == "High"):
            ui.tappable("".join(f"<div class='headline'><b>{escape(e['name'])}</b><div class='why'>{escape(e['when'])}</div><div>{escape(e['surprise'])}</div>{watch(e['assets'])}</div>" for e in group), key=f"events_{level}")

ui.section("What would happen if")
chosen = st.selectbox("Release", events, format_func=lambda e: e["name"])
a, b, c = st.columns(3)
previous, consensus, actual = a.text_input("Previous"), b.text_input("Consensus"), c.text_input("Actual")
ui.commentary("Walk me through it", f"""You are a senior trader teaching a junior. Release: {chosen['name']}.
Previous: {previous or 'not given'}. Consensus: {consensus or 'not given'}. Actual: {actual or 'not given'}.
In under 220 words, with short headed sections: first reaction across rates, FX and shares; what clients are likely to do;
what could reverse the move; how to say it in two sentences in an interview. If numbers are missing, explain both a hot and a
cold surprise. Give directions, and be clear that any sizes are rough.""", "event_note", 500)

ui.section("Quick fire")
if st.button("Give me a question"):
    S["quick_q"] = random.choice(content["quick_fire"])
    S.pop("quick_note", None)
if "quick_q" in S:
    st.markdown(f"**{S['quick_q']}**".replace("$", "\\$"))
    answer = st.text_area("Your answer", key="quick_a", max_chars=2000)
    if answer.strip():
        ui.commentary("Mark my answer", f"""You are interviewing for a sales and trading internship. Question: {S['quick_q']}
Answer: {answer}
In under 150 words: a score out of 10, what was right, what was wrong or missing, and a model answer in three sentences.
Judge only what they wrote.""", "quick_note")
    elif not ai.ready():
        ui.source("Marking needs an AI key.")
