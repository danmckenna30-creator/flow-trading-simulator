"""The Test page: lesson questions, timed maths, interview questions and real market days."""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
import streamlit as st

from . import ai, bigdays, drills, feeds, learning, learn_box, lessons, live, store, ui

S = st.session_state
PARTS = {"lessons": "Lessons", "maths": "Maths", "interview": "Interview", "moves": "Markets"}
AREAS = ("S&T", "Markets", "Data surprises", "IBD")
NOW = time.time


# ── Lessons ──

def on_lessons():
    mine, today = learn_box.state(), learn_box.today()
    waiting = learning.due(mine, today)
    r = S.get("quiz")
    if not r:
        ui.read(f"{len(waiting)} lesson{'s are' if len(waiting) != 1 else ' is'} ready to test. Right answers come back after longer and longer gaps." if waiting
                else "Nothing's due, so this would be extra practice." if any(learning.level(mine, x.slug) for x in lessons.LESSONS) else "You haven't started any lessons yet, so these are from the easiest ones.")
        if st.button("Ask me eight", type="primary", key="quiz_start"):
            rng = np.random.default_rng()
            found = learning.round_of(mine, 8, rng, today)
            S["quiz"] = {"qs": [(slug, q, learning.shuffled(q, rng) if isinstance(q, lessons.Choice) else None) for slug, q in found], "at": 0, "right": [], "shown": False}
            st.rerun()
        return
    if r["at"] >= len(r["qs"]):
        ui.read(f"{sum(r['right'])} out of {len(r['right'])}.")
        wrong = list(dict.fromkeys(slug for (slug, _, _), good in zip(r["qs"], r["right"]) if not good))
        if wrong:
            ui.tags([lessons.BY_SLUG[s].name for s in wrong], key="quiz_wrong", before="Look at again")
        if st.button("Done", key="quiz_done"):
            del S["quiz"]
            st.rerun()
        return
    slug, q, options = r["qs"][r["at"]]
    ui.section(lessons.BY_SLUG[slug].name, f"Question {r['at'] + 1} of {len(r['qs'])}")
    if r["shown"]:
        learn_box.explain(r["right"][-1], q)
        if st.button("Next", type="primary", key=f"quiz_next_{r['at']}"):
            r.update(at=r["at"] + 1, shown=False)
            st.rerun()
        return
    with st.form(f"quiz_{r['at']}", border=False):
        answer = st.radio(ui.plain(q.ask), options, index=None, format_func=ui.plain) if options else st.text_input(ui.plain(q.ask), max_chars=20)
        if st.form_submit_button("Check", type="primary") and answer:
            good = answer == q.options[0] if options else learning.marked(q, answer)
            learning.record(mine, slug, good, today)
            r["right"].append(good)
            r["shown"] = True
            learn_box.save()
            st.rerun()


# ── Timed maths ──

def finish(r: dict):
    mine = learn_box.state()
    mine["maths"].append({"day": learning.date(learn_box.today()), "kind": r["kind"], "right": sum(r["right"]), "of": len(r["qs"]), "secs": round(float(np.mean(r["took"])), 1), "limit": r["secs"]})
    r["saved"] = True
    learn_box.save()


def answered(r: dict, typed: str):
    """Late counts as wrong, even if it's right."""
    took = NOW() - r["since"]
    q = r["qs"][r["at"]]
    r["right"].append(took <= r["secs"] + 1 and learning.marked(q, typed))
    r["typed"].append(typed if took <= r["secs"] + 1 else "")
    r["took"].append(min(took, r["secs"]))
    r.update(at=r["at"] + 1, since=NOW())


@st.fragment(run_every="1s")
def countdown(at: int):
    """Runs on its own, so it doesn't touch what you're typing."""
    r = S.get("drill")
    if not r or r["at"] != at:
        return
    left = r["secs"] - (NOW() - r["since"])
    if left <= 0:
        answered(r, "")
        st.rerun()
    st.progress(min(max(left / r["secs"], 0), 1), text=f"{left:.0f} seconds left")


def on_maths():
    mine, r = learn_box.state(), S.get("drill")
    if r and r["at"] < len(r["qs"]):
        q = r["qs"][r["at"]]
        ui.section(f"Question {r['at'] + 1} of {len(r['qs'])}", r["kind"])
        countdown(r["at"])
        with st.form(f"drill_{r['seed']}_{r['at']}", border=False):
            typed = st.text_input(ui.plain(q.ask), max_chars=20, autocomplete="off", help="Fractions are fine, like 3/8")
            if st.form_submit_button("Next", type="primary"):
                answered(r, typed)
                st.rerun()
        if st.button("Stop", key="drill_stop"):
            del S["drill"]
            st.rerun()
        return
    if r:
        if not r.get("saved"):
            finish(r)
        ui.section(f"{sum(r['right'])} out of {len(r['qs'])}", f"{np.mean(r['took']):.0f} seconds a question on average")
        for good, q, typed in zip(r["right"], r["qs"], r["typed"]):
            learn_box.explain(good, q)
            if not good:
                ui.source(f"You put {typed}." if typed.strip() else "Out of time, or left blank.")
    ui.section("Another set" if r else "Start a set")
    kind = st.segmented_control("Kind", list(drills.KINDS), default="Market maths", required=True, key="drill_kind") or "Market maths"
    secs = st.segmented_control("Seconds a question", [20, 30, 60, 90], default=drills.KINDS[kind], required=True, key=f"drill_secs_{kind}") or drills.KINDS[kind]
    if st.button("Start ten questions", type="primary", key="drill_start"):
        seed = int(np.random.default_rng().integers(1e9))
        S["drill"] = {"kind": kind, "secs": secs, "qs": drills.a_set(kind, 10, seed), "seed": seed, "at": 0, "since": NOW(), "right": [], "typed": [], "took": []}
        st.rerun()
    ui.source("The clock starts as soon as you press it. Some bank tests give you about 90 seconds a question.")
    if mine["maths"]:
        ui.section("Your last sets")
        ui.table([{"Day": f"{pd.Timestamp(m['day']):%d %b}", "Kind": m["kind"], "Score": f"{m['right']}/{m['of']}", "Seconds each": f"{m['secs']:.0f} of {m['limit']}"} for m in mine["maths"][-6:][::-1]], left=("Kind",))


# ── Interview ──

def bank() -> tuple[list[dict], dict]:
    content = json.loads((feeds.DATA / "practice.json").read_text(encoding="utf-8"))
    found = [{**q, "category": c, "level": l} for c, levels in content["questions"].items() for l, qs in levels.items() for q in qs]
    found += [{"q": q, "hint": "Say what moves first, then what follows, then what could reverse it.", "category": "Data surprises", "level": "Intermediate"} for q in content["quick_fire"]]
    return found, content["guides"]


def on_interview():
    questions, guides = bank()
    S.setdefault("prep_scores", [])
    scores = S["prep_scores"]
    r = S.get("round")
    if r and r["at"] < len(r["questions"]):
        ask_one(r, scores)
    for q, score, m in reversed(r["marked"] if r else []):
        with st.container():
            st.markdown(f"**{score}/10. {ui.plain(q['q'])}**")
            for title, field in (("Right", "right"), ("Missing", "missing"), ("Model answer", "model_answer"), ("Follow-up", "follow_up")):
                st.markdown(f"**{title}:** {ui.plain(m.get(field, ''))}")
    if r and r["marked"] and r["at"] >= len(r["questions"]):
        st.success(f"Done. Average {sum(s for _, s, _ in r['marked']) / len(r['marked']):.1f} out of 10.")
    averages = learning.area_scores(scores)
    if not r or r["at"] >= len(r["questions"]):
        ui.section("Start a round")
        ui.read("Answer as you would in the room. Ones you struggled with come back after a few days, and your weaker areas come up more.")
        a, b, c = st.columns(3)
        area = a.selectbox("Area", ["All but IBD", *AREAS], key="area")
        level = b.selectbox("Level", ["Mixed", "Beginner", "Intermediate", "Advanced"], key="level")
        count = c.selectbox("Questions", [1, 3, 5], index=1, key="count")
        pool = [q for q in questions if (area == q["category"] or (area == "All but IBD" and q["category"] != "IBD")) and level in ("Mixed", q["level"])]
        if not pool:
            ui.source("There aren't any at that level. Data surprises are all intermediate.")
        elif st.button("Start", type="primary", key="interview_start"):
            S["round"] = {"questions": learning.interview(pool, scores, count, np.random.default_rng(), learn_box.today()), "at": 0, "marked": []}
            st.rerun()
    if averages:
        ui.section("Progress", f"{len(scores)} answered, average score out of 10")
        ui.bars(pd.Series(averages), fmt=".1f", key="prep_bars")
    ui.section("Know these cold")
    for title, text in guides.items():
        with st.expander(title):
            st.markdown(text.replace("\\$", "$").replace("$", "\\$"))


def ask_one(r: dict, scores: list):
    q = r["questions"][r["at"]]
    ui.section(q["q"], f"{q['category']}, {q['level'].lower()}. Question {r['at'] + 1} of {len(r['questions'])}")
    with st.expander("Hint"):
        st.markdown(ui.plain(q["hint"]))
    with st.form(f"answer_{r['at']}_{q['q'][:40]}"):
        answer = st.text_area("Your answer", height=150, max_chars=3000)
        go = st.form_submit_button("Mark it", type="primary", disabled=not ai.ready())
    if not ai.ready():
        ui.source("Marking needs an AI key.")
    if go and answer.strip():
        m = mark(f"""You are interviewing a student for a {'sales and trading' if q['category'] != 'IBD' else 'investment banking'} internship at a London bank.
Question ({q['level']}): {q['q']}
Answer: {answer}
Reply with JSON only: score (whole number 0 to 10, 7 or more only if you would pass them), right (one or two sentences on
what was correct), missing (one or two sentences on errors or gaps), model_answer (three to five sentences), follow_up
(one question). Judge only what they wrote.""")
        if m:
            r["marked"].append((q, m["score"], m))
            r["at"] += 1
            scores.append({"category": q["category"], "level": q["level"], "question": q["q"][:60], "score": m["score"], "day": learning.date(learn_box.today())})
            S["prep_scores"] = scores[-learning.KEEP:]
            if S.get("username"):
                store.save_user(S["username"], "prep_scores", S["prep_scores"])
            st.rerun()


def mark(prompt: str) -> dict | None:
    """The AI's marks, or nothing if they can't be used."""
    with st.spinner("Marking"):
        try:
            m = ai.ask(prompt, 600, as_json=True)
            return m | {"score": max(0, min(10, int(m["score"])))}
        except ai.Unavailable as e:
            st.warning(str(e))
        except (KeyError, TypeError, ValueError):
            st.warning("The marking came back garbled, so nothing was scored. Try again.")
    return None


# ── Market days ──

@st.cache_data(ttl=3600, show_spinner="Finding a day")
def _days() -> pd.DataFrame:
    return bigdays.days({n: s for n in bigdays.MARKETS if len(s := live.line(n)) > 100})


def on_moves():
    mine, found = learn_box.state(), _days()
    if found.empty:
        ui.source("Market prices aren't loading right now.")
        return
    if "move" not in S:
        had = {m["date"] for m in mine["moves"]}
        fresh = [d for d in found.index if learning.date(d) not in had] or list(found.index)
        rng = np.random.default_rng()
        story = str(rng.choice(sorted(set(found.loc[fresh, "story"]))))                  # an even mix, because some stories are much rarer
        S["move"] = {"day": fresh[0] if len(fresh) == 1 else rng.choice([d for d in fresh if found.loc[d, "story"] == story]), "said": None, "marks": None}
    m = S["move"]
    day = pd.Timestamp(m["day"])
    if day not in found.index:
        del S["move"]
        st.rerun()
    row = found.loc[day]
    ui.section("What was going on?", "A real day from the last two years. These are the closing moves")
    ui.table(bigdays.table(row), tones=("Move",))
    if not m["said"]:
        with st.form("story", border=False):
            pick = st.radio("Which story fits best?", list(bigdays.STORIES), index=None)
            if st.form_submit_button("Check", type="primary") and pick:
                m["said"] = pick
                mine["moves"].append({"day": learning.date(learn_box.today()), "date": learning.date(day), "right": pick == row["story"]})
                learn_box.save()
                st.rerun()
        return
    good = m["said"] == row["story"]
    st.markdown(f"**{'Right' if good else 'Not quite'}.** {row['story']}. {bigdays.STORIES[row['story']]}")
    out = bigdays.came_out(day, live.release_dates())
    ui.read(f"It was {day:%A} {day.day} {day:%B %Y}." + (f" That day had the {' and the '.join(out)}, though that may not be what did it." if out else " None of the big scheduled releases came out, so it was something else."))
    if out:
        ui.tags(out, key="move_releases", before="Open")
    ui.source("The label comes only from which way shares and yields went, so a day with two things going on can fit it badly.")
    ui.section("Now say it out loud")
    if m["marks"]:
        for title, field in ((f"{m['marks']['score']}/10. Right", "right"), ("Missing", "missing"), ("Model answer", "model_answer")):
            st.markdown(f"**{title}:** {ui.plain(m['marks'].get(field, ''))}")
        ui.source("Written by AI, which only saw the moves above. It doesn't know what the news was.")
    else:
        with st.form("explain", border=False):
            text = st.text_area("Explain the day in three or four sentences, as if a trader asked you", height=130, max_chars=2000)
            go = st.form_submit_button("Mark it", disabled=not ai.ready())
        if go and text.strip() and (marks := mark(bigdays.prompt(day, row, out, text))):
            m["marks"] = marks
            st.rerun()
    if st.button("Another day", type="primary", key="move_next"):
        del S["move"]
        st.rerun()
    done = mine["moves"]
    if len(done) >= 3:
        ui.source(f"You've matched {sum(x['right'] for x in done)} of {len(done)} days.")


def page():
    asked = st.query_params.get("part", "lessons")
    start = PARTS.get(asked, "Lessons")
    ui.page("Test", "Lessons, maths, interviews and markets")
    if not S.get("username"):
        ui.read("Sign in to use the tests. They remember what you've got right, so they need an account. The lessons are open to everyone.")
        ui.tags([x.name for x in lessons.LESSONS if not x.needs], key="test_guest", before="Try a lesson")
        return
    part = st.segmented_control("Part", list(PARTS.values()), default=start, required=True, key=f"test_part_{asked}", label_visibility="collapsed", width="stretch") or start
    {"Lessons": on_lessons, "Maths": on_maths, "Interview": on_interview, "Markets": on_moves}[part]()
