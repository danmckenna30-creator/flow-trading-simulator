import json
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from algo_lab import momentum, simple
from terminal import feeds, live, replay, store, ui

S = st.session_state
S.setdefault("rule_calls", [])        # practice: [case, took, out]
S.setdefault("rule_live", [])         # live: {market, seen, made, side, took, out}
user = S.get("username")
cases = feeds.simple_cases()
test = json.loads((feeds.DATA / "simple_test.json").read_text())["build"]       # run once, on 25 December 2026
today = lambda: datetime.now(timezone.utc).date().isoformat()


def save(key: str):
    if user and not store.save_user(user, key, S[key]):
        st.warning("That call didn't save to your account. It'll still count until you close this page.")


def pounds(x: float) -> str:
    return f"{'+' if x > 0.5 else ''}{ui.money(x)}"


def scoreboard(calls: list[dict], key: str):
    s = simple.scores(calls)
    ui.strip([("You", pounds(s["you"]), f"took {s['took']} of {s['shown']}", ui.tone(s["you"])),
              ("The rule", pounds(s["rule"]), "took them all", ui.tone(s["rule"])),
              ("Your judgement", pounds(s["you"] - s["rule"]), "the gap", ui.tone(s["you"] - s["rule"]))])
    shown = lambda x: "" if x is None else (pounds(x), x)
    ui.table([{"Where the gap comes from": "Average signal you took, if left to the rule", "Result": shown(s["taken"])},
              {"Where the gap comes from": "Average signal you skipped", "Result": shown(s["skipped"])},
              {"Where the gap comes from": "Added by getting out early", "Result": shown(s["exits"])}], tones=("Result",))
    if s["shown"] > 1:
        frame = s["running"].rename(columns={"you": "You", "rule": "The rule"})
        frame.index = range(1, len(frame) + 1)
        ui.chart(ui.lines(frame, [ui.BLUE, ui.MUTED], fmt=",.0f"), 240, key=key)
    if s["beats"] is not None:
        ui.read(f"Your picks beat {s['beats']:.0%} of random ones. It takes 95% to say it's more than luck.")
    ui.source("In pounds, after costs. A few signals say very little, because most of the rule's money comes from a handful of trades.")


ui.page("You vs the rule", f"{len(S['rule_calls'])} of {len(cases)} practice signals")
ui.read("The rule watches momentum and says buy or sell. You decide whether to take it, and when to get out. Then we see who did better.")
if not user:
    ui.source("You're a guest, so your calls disappear when you close this page. Sign in to keep them.")
view = st.segmented_control("View", ["Practice", "Live", "Scores", "The test"], default="Practice", label_visibility="collapsed", key="rule_view") or "Practice"

# ── Practice ───────────────────────────────────────────────────────────────

if view == "Practice":
    called = {c[0]: c for c in S["rule_calls"]}
    showing = S.get("rule_reveal")
    if showing is not None:
        case, (_, took, out) = cases[showing], called[showing]
        you, end = simple.yours(case, took, out), simple.exit_day(case, out)
        did = "bought" if case["side"] > 0 else "sold"
        ui.section(case["market"], f"The rule {did} on {pd.Timestamp(case['day']):%d %B %Y} and got out on {pd.Timestamp(case['end']):%d %B %Y}"
                                   + (", because the practice years end there" if case["cut"] else ""))
        ui.strip([("You", pounds(you) if took else "Skipped", f"{end - case['enter']} trading days" if took else "£0", ui.tone(you)),
                  ("The rule", pounds(case["rule"]), f"{case['leave'] - case['enter']} trading days", ui.tone(case["rule"]))])
        better = you - case["rule"]
        ui.result("Your call was better." if better > 0.5 else "The rule was better." if better < -0.5 else "Same as the rule.",
                  f"The difference was {ui.money(abs(better))}." if abs(better) > 0.5 else "", ui.tone(round(better)))
        fig = ui.lines(pd.DataFrame({"Price, signal day = 100": case["price"]}, [k - case["seen"] for k in range(len(case["price"]))]), [ui.INK], fmt=".1f")
        fig.add_vline(x=0, line=dict(color=ui.UP if case["side"] > 0 else ui.DOWN, width=1))
        if took and end < case["leave"]:
            fig.add_vline(x=end - case["seen"], line=dict(color=ui.BLUE, width=1, dash="dash"),
                          annotation=dict(text="You got out", font=dict(color=ui.INK)), annotation_position="top left")
        ui.chart(fig, 280, legend=False, key="rule_after")
        ui.source("Trading days from the signal across the bottom.")
        if st.button("Next one", type="primary"):
            S["rule_reveal"] = None
            st.rerun()
    else:
        left = [k for k in range(len(cases)) if k not in called]
        if not left:
            ui.read("You've done all of them. Have a look at your scores.")
            st.stop()
        ui.section(f"Signal {len(called) + 1}", "A real commodity before 2015. The name and date show once you've finished")
        answer = replay.play(cases[left[0]], simple.LINE, simple.COST, key=f"replay_{left[0]}")
        if answer:
            S["rule_calls"].append([left[0], bool(answer["took"]), answer["out"]])
            S["rule_reveal"] = left[0]
            save("rule_calls")
            st.rerun()
        ui.source("Every trade is sized so a normal month's move is worth £1,000. You get in, and out, at the close after you press.")

# ── Live ───────────────────────────────────────────────────────────────────

elif view == "Live":
    prices = {m: p for m, (p, _) in live.commodity_history(momentum.MARKETS).items() if len(p) > 2 * simple.LOOKBACK}
    if not prices:
        ui.section("Right now")
        ui.read("Prices didn't load, so there's nothing to show. Try again in a few minutes.")
        st.stop()
    readings = {m: simple.now(p, m) for m, p in prices.items()}
    made = {(c["market"], c["seen"]) for c in S["rule_live"]}
    waiting = [r for m, r in readings.items() if r["age"] < simple.DAYS_TO_CALL and (m, str(r["since"].date())) not in made]
    ui.section("Your decision", f"Prices to {max(r['date'] for r in readings.values()):%d %B %Y}")
    for r in waiting:
        buy, m = r["side"] > 0, r["market"]
        ui.result("BUY" if buy else "SELL", f"{m}. The rule spoke on {r['since']:%d %B}. The price is {r['momentum']:+.1f}% over the last year.", "up" if buy else "down")
        ui.chart(ui.lines(pd.DataFrame({m: prices[m].tail(simple.BEFORE)}), [ui.INK]), 220, legend=False, key=f"wait_{m}")
        a, b, _ = st.columns([1, 1, 3])
        took = True if a.button("Take it", key=f"take_{m}", type="primary") else False if b.button("Skip it", key=f"skip_{m}") else None
        if took is not None:
            S["rule_live"].append({"market": m, "seen": str(r["since"].date()), "made": today(), "side": r["side"], "took": took, "out": None})
            save("rule_live")
            st.rerun()
    if not waiting:
        ui.read("Nothing to decide right now. The rule changes its mind about eight times a year across all 13 markets, and you get three trading days each time.")

    rows, results = [], [(c, simple.live_result(prices[c["market"]], c)) for c in S["rule_live"] if c["market"] in prices]
    for c, r in reversed(results):
        rows.append({"Market": c["market"], "Call": ("Bought" if c["side"] > 0 else "Sold") if c["took"] else "Skipped", "Status": r["status"],
                     "You": (pounds(r["you"]), r["you"]), "The rule": (pounds(r["rule"]), r["rule"])})
    if rows:
        ui.section("Your live calls", "Pounds so far, after costs")
        ui.table(rows, left=("Call", "Status"), tones=("You", "The rule"))
        riding = [c for c, r in results if c["took"] and not c["out"] and r["status"] == "Open"]
        if riding:
            pick = st.selectbox("Get out early", range(len(riding)), format_func=lambda k: riding[k]["market"], index=None, placeholder="Pick a trade")
            if pick is not None and st.button("Get out at the next close"):
                riding[pick]["out"] = today()
                save("rule_live")
                st.rerun()

    ui.section("What it's watching", "1.00 is a normal year's move. It buys at 0.50 and sells at -0.50, and in between it keeps what it has")
    away = lambda r: r["strength"] + simple.LINE if r["side"] > 0 else simple.LINE - r["strength"]
    ui.table([{"Market": r["market"], "The rule has": "Bought" if r["side"] > 0 else "Sold", "Since": f"{r['since']:%d %b %Y}",
               "Over a year": (f"{r['momentum']:+.1f}%", r["momentum"]), "Momentum": f"{r['strength']:+.2f}"} for r in sorted(readings.values(), key=away)],
             left=("The rule has", "Since"), tones=("Over a year",), hide=("Since",))
    ui.source("The one closest to changing is at the top. This is practice money, and nothing here places a trade. Prices from Yahoo Finance.")

# ── Scores ─────────────────────────────────────────────────────────────────

elif view == "Scores":
    ui.section("Practice")
    if S["rule_calls"]:
        scoreboard([{"rule": cases[k]["rule"], "took": t, "you": simple.yours(cases[k], t, o)} for k, t, o in S["rule_calls"]], "rule_practice")
    else:
        ui.read("Play a few practice signals first.")
    ui.source("Live calls keep their own score on the Live tab.")

# ── The test ───────────────────────────────────────────────────────────────

else:
    ok = simple.passed(test)
    ui.section("Does the rule work on its own?", f"{test['trades']} trades in 13 commodities, to the end of 2014, after costs")
    ui.result("Passed." if ok else "Failed.", f"It made {ui.money(test['total'])}, but that isn't far enough from luck." if not ok else f"It made {ui.money(test['total'])}.",
              "up" if ok else "down")
    ui.table([{"To pass": "Makes money after costs", "Needed": "Above £0", "Got": ui.money(test["total"])},
              {"To pass": "Beats the same trades on random dates", "Needed": "95%", "Got": f"{test['beats']:.0%}"},
              {"To pass": "Chance there's no real profit", "Needed": "Under 5%", "Got": f"{test['chance_of_nothing']:.0%}"}])
    ui.section("What it's like to follow")
    ui.table([{"": "Trades that made money", "Result": f"{test['won']:.0%}"}, {"": "Typical trade", "Result": ui.money(test["typical"])},
              {"": "Average trade", "Result": ui.money(test["average"])}, {"": "Made by the best five trades", "Result": ui.money(test["best5"])},
              {"": "Worst fall along the way", "Result": ui.money(test["fall"])},
              {"": "Just buying and holding instead", "Result": ui.money(test["holding"])}])
    ui.read("It loses a little most of the time and makes it back on a few huge trades. So skipping one winner, or getting out of it early, can cost more "
            "than dodging lots of losers saves. That's what your judgement is up against.")
    ui.section("Would other settings do better?", "Total made, by how far it looks back and where the line is")
    names = {21: "A month", 63: "3 months", 126: "6 months", 252: "A year"}
    got = {(o["lookback"], o["line"]): o["total"] for o in test["others"]}
    ui.table([{"Looks back": names[k], **{f"Line {x:g}": (ui.short(got[k, x]), got[k, x]) for x in simple.TRY_LINES}} for k in simple.TRY_LOOKBACKS],
             tones=tuple(f"Line {x:g}" for x in simple.TRY_LINES))
    ui.source("All of them made money, which is encouraging, but none of the others was checked against luck. Picking the best one afterwards would be "
              "fooling ourselves, so the rule keeps the settings we wrote down first: a year, and a line of 0.5.")
    ui.source("It failed the first years, so 2015 onwards wasn't tested. Yahoo joins one futures contract to the next without adjusting for the gap, "
              "so some of this profit wouldn't be real. That matters most for natural gas and live cattle.")
