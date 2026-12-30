from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from algo_lab import judge
from terminal import feeds, store, ui

S = st.session_state
S.setdefault("crowd_calls", [])       # practice: [case, call, sure, why]
S.setdefault("live_calls", [])        # live: the same, with the crowd's name and the day the call was made
user = S.get("username")
cases, live_store = feeds.crowd_cases(), feeds.crowd_live()
SIZE = {"big": "Big company", "smaller": "Mid-sized company"}


def save(key: str):
    if user and not store.save_user(user, key, S[key]):
        st.warning("That call didn't save to your account. It'll still count until you close this page.")


def draw(case: dict, key: str, upto: int | None = None, dates: list | None = None):
    """The share against similar ones, and how big the crowd was. upto cuts off what hasn't happened yet."""
    price, similar = case["price"][:upto], case["similar"][:upto]
    days = dates[:upto] if dates else [k - judge.BEFORE for k in range(len(price))]
    ui.chart(ui.lines(pd.DataFrame({"This share": price, "Similar shares": similar}, days) - 100, [ui.BLUE, ui.MUTED], fmt="+.1f", suffix="%")
             .add_vline(x=days[judge.BEFORE], line=dict(color=ui.RULE, width=1, dash="dash")), 260, key=f"{key}_price", x="Day {}")
    fig = go.Figure(go.Bar(x=days[:judge.BEFORE + 1], y=case["crowd"], marker_color=ui.ORANGE, hovertemplate="%{y:.1f} times usual<extra></extra>"))
    fig.add_hline(y=1, line=dict(color=ui.INK, width=1, dash="dash"))
    fig.update_xaxes(range=[days[0], days[-1]])
    ui.chart(fig, 120, legend=False, key=f"{key}_crowd", x="Day {}")


def facts(case: dict):
    now, week = case["price"][judge.BEFORE], case["price"][judge.BEFORE - 5]
    month = case["price"][judge.BEFORE - 21]
    ui.strip([("Last week", f"{(now / week - 1) * 100:+.1f}%", "price"), ("Last month", f"{(now / month - 1) * 100:+.1f}%", "price"),
              ("Crowd", f"{sum(case['crowd'][-5:]) / 5:.1f}x", "usual, last 5 days"), (case["sector"], SIZE[case["size"]].split()[0], "company")])


def ask(key: str) -> tuple | None:
    """The three questions. Returns the answers once they're locked in."""
    with st.form(key, border=False):
        call = st.radio("Over the next month, against similar shares", judge.CALLS, index=None, horizontal=True)
        a, b = st.columns(2)
        sure = a.radio("How sure are you?", judge.SURE, horizontal=True)
        why = b.selectbox("Main reason", judge.REASONS, index=None, placeholder="Pick one")
        if st.form_submit_button("Lock it in", type="primary"):
            if call and why:
                return call, sure, why
            st.error("Pick a call and a reason first.")
    return None


def scoreboard(calls: list[dict], key: str):
    s = judge.scores(calls)
    ui.strip([("You", f"{s['you']:+.2f}%", "a crowd", ui.tone(s["you"])), ("Computer", f"{s['computer']:+.2f}%", "rides them all", ui.tone(s["computer"])),
              ("Both", f"{s['both']:+.2f}%", "rides the ones you'd ride", ui.tone(s["both"])),
              ("Right", f"{s['right']} of {s['made']}", f"needs {s['needed']}" if s["needed"] else "mix your calls up")])
    if s["made"] >= 20 and s["needed"]:
        ui.result("More than luck." if s["right"] >= s["needed"] else "Could still be luck.",
                  f"Your own calls, dealt out at random, would get {s['needed']} or more right less than 1 time in 20.",
                  "up" if s["right"] >= s["needed"] else "")
    elif s["made"] < 20:
        ui.read(f"Too early to say. {20 - s['made']} more calls that aren't skips and I'll tell you if it looks like skill.")
    lines = s["running"].set_axis(["You", "Computer", "Both"], axis=1)
    lines.index = range(1, len(lines) + 1)
    if len(lines) > 1:
        ui.chart(ui.lines(lines, fmt="+.1f", suffix="%"), 240, key=f"{key}_running", x="Call {}")
    ui.section("What works for you", "How often each kind of call was right, and what it made after costs")
    for title, rows in (("Call", s["by_call"]), ("How sure", s["by_sure"]), ("Reason", s["by_why"])):
        ui.table([{title: r["name"], "Calls": r["calls"], "Right": f"{r['right']:.0%}", "Average": (f"{r['average']:+.1f}%", r["average"])} for r in rows],
                 tones=("Average",))
    ui.source("Right means the share beat similar ones if you rode it, or lagged them if you bet against it. A handful of calls in a row says very "
              "little. About 100 is when it starts to mean something.")


ui.page("Crowd game", f"{len(S['crowd_calls'])} of {len(cases)} practice calls")
ui.read("The computer finds shares where small investors have just started piling in. You decide what to do about it. Then we see who was right.")
if not user:
    ui.source("You're a guest, so your calls disappear when you close this page. Sign in to keep them.")
view = st.segmented_control("View", ["Practice", "Live", "Scores"], default="Practice", label_visibility="collapsed", key="judge_view") or "Practice"

# ── Practice ───────────────────────────────────────────────────────────────

if view == "Practice":
    called = {c[0]: c for c in S["crowd_calls"]}
    showing = S.get("crowd_reveal")
    if showing is not None:
        case, (_, call, sure, why) = cases[showing], called[showing]
        ok, made = judge.right(call, case["result"]), judge.profit(call, case["result"], case["size"])
        ui.section(case["name"], f"{case['ticker']}, spotted on {pd.Timestamp(case['day']):%d %B %Y}")
        ui.result({True: "Right.", False: "Wrong.", None: "Skipped."}[ok],
                  f"Over the next month it {'beat' if case['result'] > 0 else 'lagged'} similar shares by {abs(case['result']):.1f}%. "
                  + (f"You {'rode it' if call == judge.RIDE else 'bet against it'} and {'made' if made > 0 else 'lost'} {abs(made):.1f}% after costs."
                     if ok is not None else "You stayed out."), {True: "up", False: "down", None: ""}[ok])
        draw(case, "after")
        if st.button("Next one", type="primary"):
            S["crowd_reveal"] = None
            st.rerun()
    else:
        left = [k for k in range(len(cases)) if k not in called]
        if not left:
            ui.read("You've done all of them. Have a look at your scores.")
            st.stop()
        case = cases[left[0]]
        ui.section(f"Case {len(called) + 1}", "A real US share between 2010 and 2019. % from the day the crowd was spotted. The bars are trading away "
                                              "from the exchanges, as a multiple of usual")
        draw(case, "before", judge.BEFORE + 1)
        facts(case)
        answer = ask(f"practice_{left[0]}")
        if answer:
            S["crowd_calls"].append([left[0], *answer])
            S["crowd_reveal"] = left[0]
            save("crowd_calls")
            st.rerun()
        ui.source("No company filing explains most of this climb. The name and date show once you've made your call.")

# ── Live ───────────────────────────────────────────────────────────────────

elif view == "Live":
    newest = live_store["newest"]
    known = {f"{c['ticker']} {c['day']}": c for c in live_store["game"]}
    made = {c[0]: c for c in S["live_calls"]}
    waiting = {k: c for k, c in known.items() if judge.can_call(c, newest) and k not in made}
    ui.section("Crowds right now", f"US shares to {pd.Timestamp(newest):%d %B %Y}. Updated every weekday after the US market closes")
    if waiting:
        pick = st.selectbox("Crowd", list(waiting), format_func=lambda k: f"{waiting[k]['name']} ({waiting[k]['ticker']})", label_visibility="collapsed")
        case = waiting[pick]
        draw(case, "live", dates=case["days"])
        facts(case)
        st.markdown(f"[News](https://finance.yahoo.com/quote/{case['ticker']}/news) and "
                    f"[company filings](https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={case['ticker']}&type=8-K). "
                    "Read them first. Spotting a real reason is what you can do and the computer can't.")
        answer = ask(f"live_{pick}")
        if answer:
            S["live_calls"].append([pick, *answer, datetime.now(timezone.utc).date().isoformat()])
            save("live_calls")
            st.rerun()
    else:
        ui.read("Nothing to call right now. Two or three turn up in a normal week, and you get three trading days to decide.")
    rows = []
    for name, call, sure, why, day in reversed(S["live_calls"]):
        if name in known:
            now = judge.live_result(known[name], day)
            started = now["status"] != "Waiting for the next close"
            p = judge.profit(call, now["result"], known[name]["size"], now["days"])
            rows.append({"Share": known[name]["ticker"], "Call": call, "Why": why, "Status": f"Day {now['days']}" if now["status"] == "Open" else now["status"],
                         "Against similar": f"{now['result']:+.1f}%" if started else "", "You": (f"{p:+.1f}%", p) if started else ""})
    if rows:
        ui.section("Your live calls")
        ui.table(rows, left=("Call", "Why", "Status"), tones=("You",), hide=("Why", "Against similar"))
    ui.source("A live call gets in at the first US close after the day you make it, and is scored a month later. It can't be changed.")

# ── Scores ─────────────────────────────────────────────────────────────────

else:
    ui.section("Practice")
    if S["crowd_calls"]:
        scoreboard([{"call": c, "sure": s, "why": w, "result": cases[k]["result"], "size": cases[k]["size"]} for k, c, s, w in S["crowd_calls"]], "practice")
    else:
        ui.read("Make a few practice calls first.")
    known = {f"{c['ticker']} {c['day']}": c for c in live_store["game"]}
    done = [(c, known[c[0]], judge.live_result(known[c[0]], c[4])) for c in S["live_calls"] if c[0] in known]
    done = [{"call": c[1], "sure": c[2], "why": c[3], "result": r["result"], "size": case["size"]} for c, case, r in done if r["status"] == "Done"]
    ui.section("Live", "Calls that have had their full month")
    if done:
        scoreboard(done, "live_score")
    else:
        ui.read("None have finished yet.")
