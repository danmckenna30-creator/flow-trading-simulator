import json
import random

import pandas as pd
import streamlit as st

from terminal import ai, feeds, store, ui

S = st.session_state
content = json.loads((feeds.DATA / "practice.json").read_text(encoding="utf-8"))
bank = [{**q, "category": c, "level": l} for c, levels in content["questions"].items() for l, qs in levels.items() for q in qs]
S.setdefault("prep_scores", [])


def save_scores():
    if S.get("username"):
        store.save_user(S["username"], "prep_scores", S["prep_scores"])


st.title("Interview practice")
scores = pd.DataFrame(S["prep_scores"])
if scores.empty:
    ui.read("Answer as you would in the room. You get a score, what was missing and a model answer.")
else:
    averages = scores.groupby("category")["score"].mean()
    ui.read(f"<b>{len(scores)}</b> questions answered, averaging <b>{scores['score'].mean():.1f}</b> out of 10."
            + (f" Weakest area: {averages.idxmin()}." if len(averages) > 1 else ""))

a, b, c = st.columns(3)
category = a.selectbox("Area", ["S&T", "Markets", "IBD", "All"])
level = b.selectbox("Level", ["Beginner", "Intermediate", "Advanced", "Mixed"])
count = c.selectbox("Questions", [1, 5], format_func=lambda n: "One" if n == 1 else "A set of five")
if st.button("Start", type="primary"):
    pool = [q for q in bank if category in ("All", q["category"]) and level in ("Mixed", q["level"])]
    S["round"] = {"questions": random.sample(pool, min(count, len(pool))), "at": 0, "marked": []}

if "round" in S:
    r = S["round"]
    if r["at"] < len(r["questions"]):
        q = r["questions"][r["at"]]
        st.header(q["q"])
        st.caption(f"{q['category']}, {q['level'].lower()}. Question {r['at'] + 1} of {len(r['questions'])}.")
        with st.expander("Hint"):
            st.markdown(q["hint"].replace("$", "\\$"))
        with st.form(f"answer_{q['q']}"):
            answer = st.text_area("Your answer", height=150, max_chars=3000)
            go = st.form_submit_button("Mark it", type="primary", disabled=not ai.ready())
        if not ai.ready():
            st.caption("Marking needs an OpenAI key.")
        if go and answer.strip():
            with st.spinner("Marking"):
                try:
                    m = ai.ask(f"""You are interviewing a student for a {q['category']} internship at a London bank.
Question ({q['level']}): {q['q']}
Answer: {answer}
Reply with JSON only: score (whole number 0 to 10, 7 or more only if you would pass them), right (one or two sentences on
what was correct), missing (one or two sentences on errors or gaps), model_answer (three to five sentences), follow_up
(one question). Judge only what they wrote.""", 600, as_json=True)
                    score = max(0, min(10, int(m["score"])))
                except ai.Unavailable as e:
                    st.warning(str(e))
                except (KeyError, TypeError, ValueError):
                    st.warning("The marking came back garbled, so nothing was scored. Try again.")
                else:
                    r["marked"].append((q, score, m))
                    r["at"] += 1
                    S["prep_scores"].append({"category": q["category"], "level": q["level"], "question": q["q"][:60], "score": score})
                    save_scores()
                    st.rerun()
    for q, score, m in reversed(r["marked"]):
        with st.container(border=True):
            st.markdown(f"**{score}/10. {q['q']}**".replace("$", "\\$"))
            for title, field in (("Right", "right"), ("Missing", "missing"), ("Model answer", "model_answer"), ("Follow-up", "follow_up")):
                st.markdown(f"**{title}:** {m.get(field, '')}".replace("$", "\\$"))
    if r["marked"] and r["at"] >= len(r["questions"]):
        st.success(f"Done. Average {sum(s for _, s, _ in r['marked']) / len(r['marked']):.1f} out of 10.")

if not scores.empty:
    st.header("Progress")
    ui.bars(averages, fmt=".1f", key="prep_bars")
    weak = scores[scores["score"] <= 5].tail(3)["question"].tolist()
    ui.commentary("Teach me my weakest area", f"""You are a finance tutor. The student is weakest at {averages.idxmin()} and
recently struggled with: {weak or 'nothing in particular'}. In under 300 words teach the core idea in plain English, one
worked example with numbers, a strong spoken interview answer, and one practice question.""", "lesson", 700)
    if st.button("Clear my scores"):
        S["prep_scores"] = []
        save_scores()
        st.rerun()

st.header("Know these cold")
for title, text in content["guides"].items():
    with st.expander(title):
        st.markdown(text.replace("\\$", "$").replace("$", "\\$"))
