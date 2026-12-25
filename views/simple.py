import json
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from algo_lab import momentum, simple
from terminal import feeds, live, replay, store, ui

S = st.session_state
S.setdefault("rule_calls", [])        # practice: [case, took, out, helper, line, cut, half, target]. Older ones are shorter
S.setdefault("rule_live", [])         # live: {market, seen, made, side, took, out}
user = S.get("username")
S.setdefault("rule_settings", [simple.LINE, simple.CUT, 0])
S.setdefault("rule_tries", [])        # every pair of settings you've looked at
line, cut, target = (*S["rule_settings"], 0)[:3]        # saved without a take profit before there was one
STANDARD = (simple.LINE, simple.CUT)
cases = live.rule_signals(line)


def full(call: list) -> tuple:
    """A practice call with the settings it was made under. Before the sliders, everything was standard."""
    k, took, out, *rest = call
    return k, took, out, *rest, *(None, simple.LINE, simple.CUT, None, 0)[len(rest):]


mine = [c for c in map(full, S["rule_calls"]) if c[4] == line]       # a different line means different signals
results = json.loads((feeds.DATA / "simple_test.json").read_text())               # each run once, on 25 December 2026
test, steam = results["build"], results["steam"]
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
    if e := simple.exits(calls):
        ui.section("Does the steam reading help you get out?", "What getting out early added to an average trade you took, next to leaving it to the rule")
        ui.table([{"Your exits": f"With the steam reading ({e['n_with']} so far)", "Added": (pounds(e["with"]), e["with"])},
                  {"Your exits": f"Without it ({e['n_without']} so far)", "Added": (pounds(e["without"]), e["without"])}], tones=("Added",))
        ui.source(f"The gap is bigger than {e['beats']:.0%} of random splits. It takes 95% to say it's more than luck."
                  if min(e["n_with"], e["n_without"]) >= 10 else "It needs at least 10 of each before it's worth reading anything into.")
        ui.section("Trade by trade")
    if s["shown"] > 1:
        frame = s["running"].rename(columns={"you": "You", "rule": "The rule"})
        frame.index = range(1, len(frame) + 1)
        ui.chart(ui.lines(frame, [ui.BLUE, ui.MUTED], fmt=",.0f"), 240, key=key)
    if s["beats"] is not None:
        ui.read(f"Your picks beat {s['beats']:.0%} of random ones. It takes 95% to say it's more than luck.")
    ui.source("In pounds, after costs. A few signals say very little, because most of the rule's money comes from a handful of trades.")


ui.page("You vs the rule", f"{len(mine)} of {len(cases)} practice signals")
ui.read("The rule watches momentum and says buy or sell. You decide whether to take it, and when to get out. Then we see who did better.")
if not user:
    ui.source("You're a guest, so your calls disappear when you close this page. Sign in to keep them.")
view = st.segmented_control("View", ["Practice", "Live", "Scores", "The test"], default="Practice", label_visibility="collapsed", key="rule_view") or "Practice"

# ── Practice ───────────────────────────────────────────────────────────────

if view == "Practice":
    called = {c[0]: c for c in mine}
    showing = S.get("rule_reveal")
    if showing is not None:
        case, (_, took, out, helper, _, steam_at, half, aim) = cases[showing], called[showing]
        you, end = simple.yours(case, took, out, half), simple.exit_day(case, out)
        did = "bought" if case["side"] > 0 else "sold"
        ui.section(case["market"], f"The rule {did} on {pd.Timestamp(case['day']):%d %B %Y} and got out on {pd.Timestamp(case['end']):%d %B %Y}"
                                   + (", because the practice years end there" if case["cut"] else ""))
        ui.strip([("You", pounds(you) if took else "Skipped", f"{end - case['enter']} trading days" if took else "£0", ui.tone(you)),
                  ("The rule", pounds(case["rule"]), f"{case['leave'] - case['enter']} trading days", ui.tone(case["rule"]))])
        if aim and out is not None and out == simple.hit_profit(case, aim) and half is None:
            ui.read(f"Your take profit of {ui.money(aim)} got you out.")
        if took and half is not None:
            a, b = simple.halves(case, out, half)
            ui.table([{"Your two halves": "The half you sold on the way", "Made": (pounds(a), a)}, {"Your two halves": "The half you kept", "Made": (pounds(b), b)}],
                     tones=("Made",))
        better = you - case["rule"]
        ui.result("Your call was better." if better > 0.5 else "The rule was better." if better < -0.5 else "Same as the rule.",
                  f"The difference was {ui.money(abs(better))}." if abs(better) > 0.5 else "", ui.tone(round(better)))
        fig = ui.lines(pd.DataFrame({"Price, signal day = 100": case["price"]}, [k - case["seen"] for k in range(len(case["price"]))]), [ui.INK], fmt=".1f")
        fig.add_vline(x=0, line=dict(color=ui.UP if case["side"] > 0 else ui.DOWN, width=1))
        if took and half is not None:
            fig.add_vline(x=simple.exit_day(case, half) - case["seen"], line=dict(color=ui.ORANGE, width=1, dash="dash"),
                          annotation=dict(text="Half", font=dict(color=ui.INK)), annotation_position="bottom left")
        if took and end < case["leave"]:
            fig.add_vline(x=end - case["seen"], line=dict(color=ui.BLUE, width=1, dash="dash"),
                          annotation=dict(text="You got out", font=dict(color=ui.INK)), annotation_position="top left")
        ui.chart(fig, 280, legend=False, key="rule_after")
        if took and helper:
            empty = simple.ran_out(case, steam_at)
            ui.read("It never ran out of steam before the rule got out." if empty is None else
                    f"It first read out of steam {empty - case['enter']} trading days in. Getting out then would have made {pounds(simple.yours(case, True, empty))}.")
        ui.source("Trading days from the signal across the bottom.")
        if st.button("Next one", type="primary"):
            S["rule_reveal"] = None
            st.rerun()
    else:
        passed = S.setdefault("rule_passed", [])                       # shown when the settings changed, so they go to the back
        left = sorted((k for k in range(len(cases)) if k not in called), key=lambda k: [line, k] in passed)
        if not left:
            ui.read("You've done all of them. Have a look at your scores.")
        else:
            now = left[0]
            ui.section(f"Signal {len(called) + 1}", "A real commodity before 2015. The name and date show once you've finished")
            helper = simple.helped(now, len(cases))
            answer = replay.play(cases[now], line, simple.COST, key=f"replay_{line}_{cut}_{target}_{now}", helper=helper, cut=cut, target=target)
            if answer:
                S["rule_calls"].append([now, bool(answer["took"]), answer["out"], helper, line, cut, answer.get("half"), target])
                S["rule_reveal"] = now
                save("rule_calls")
                st.rerun()
            ui.source("Every trade is sized so a normal month's move is worth £1,000. You get in, and out, at the close after you press.")
            ui.source("Half the signals show whether the move is running out of steam once you're in, and half don't, so we can tell if it helps you."
                      + (" This one does." if helper else " This one doesn't."))

    ui.section("Change the settings", "Changing any of them starts you on a different signal")
    with st.form("rule_sliders", border=False):
        big = st.select_slider("How big a move causes a signal", simple.LINES, line, format_func=lambda x: f"{x:.2f}",
                               help="1.00 is a normal year's move. Lower gives more signals, sooner. Higher gives fewer, later.")
        slow = st.select_slider("How slow counts as out of steam, as a share of the usual pace", simple.CUTS, cut, format_func=lambda x: f"{x:.0%}",
                                help="0% means the move has stopped. Higher warns you sooner. Below 0% waits until it's going backwards.")
        aim = st.select_slider("Take profit automatically", simple.PROFITS, target, format_func=lambda x: ui.money(x) if x else "Off",
                               help="Gets you out of the whole trade at the close after you're up this much. A normal month's move is worth £1,000.")
        a, b, _ = st.columns([1, 1, 2])
        use, reset = a.form_submit_button("Use these", type="primary"), b.form_submit_button("Back to standard")
    if use or reset:
        chosen = [*STANDARD, 0] if reset else [big, slow, aim]
        if chosen != [line, cut, target]:
            if showing is None and left:
                passed.append([line, left[0]])
            S.update(rule_settings=chosen, rule_reveal=None)
            save("rule_settings")
            if chosen[:2] not in S["rule_tries"]:
                S["rule_tries"].append(chosen[:2])
                save("rule_tries")
            st.rerun()

    tries = len({tuple(x) for x in S["rule_tries"]} | simple.SEEN)
    bar, changed = simple.needed(tries), (line, cut) != STANDARD
    columns = {"Yours": (line, cut, target), "Standard": (*STANDARD, target)} if changed else {"Standard": (*STANDARD, target)}
    got = {name: live.rule_what_if(*at) | {"beats": results["beats"][str(at[0])]} for name, at in columns.items()}
    row = lambda label, show: {"If you took every signal": label, **{name: show(g) for name, g in got.items()}}
    ui.table([row("Signals", lambda g: str(g["signals"])), row("Following the rule", lambda g: ui.short(g["rule"])),
              row("Trades that made money", lambda g: f"{g['won']:.0%}"), row("Beats random dates", lambda g: f"{g['beats']:.1%}"),
              row("Getting out when steam runs out", lambda g: ui.short(g["steam"])), row("Trades that made money, that way", lambda g: f"{g['steam_won']:.0%}"),
              *([row(f"Out at {ui.money(target)}, or when steam runs out", lambda g: ui.short(g["profit"])),
                 row("Trades that made money, taking profit", lambda g: f"{g['profit_won']:.0%}")] if target else [])])
    if changed:
        good = got["Yours"]["rule"] > 0 and got["Yours"]["beats"] >= bar
        ui.result("Clears the bar." if good else "Doesn't clear the bar.",
                  f"The rule has to beat {bar:.1%} of random dates, because {tries} settings have been looked at so far. "
                  + ("It could still be luck, so it needs a proper test on years we haven't used." if good else ""), "up" if good else "")
    ui.source("All before 2015. The more settings you try, the more likely one looks great by luck, so the bar goes up each time. "
              "Nothing here checks the steam or take profit results against luck.")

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
               "Over a year": (f"{r['momentum']:+.1f}%", r["momentum"]), "Momentum": f"{r['strength']:+.2f}", "Steam": r["steam"]} for r in sorted(readings.values(), key=away)],
             left=("The rule has", "Since", "Steam"), tones=("Over a year",), hide=("Since", "Over a year"))
    ui.source("Steam compares the last three months with the last year. Building means it's going at least as fast as usual, slowing means it's slower, and "
              "out of steam means no progress the rule's way for three months.")
    if (line, cut) != STANDARD:
        ui.source("This tab always uses the standard settings, whatever your sliders say.")
    ui.source("The one closest to changing is at the top. This is practice money, and nothing here places a trade. Prices from Yahoo Finance.")

# ── Scores ─────────────────────────────────────────────────────────────────

elif view == "Scores":
    ui.section("Practice")
    if (line, cut) != STANDARD or any(full(c)[4] != line for c in S["rule_calls"]):
        ui.source(f"These are your signals with the line at {line:.2f}. Each line has its own score. Change it at the bottom of the Practice tab.")
    if mine:                                   # the steam comparison only counts calls made with the steam slider where it is now
        scoreboard([{"rule": cases[k]["rule"], "took": t, "you": simple.yours(cases[k], t, o, x), "helper": h if at == cut else None}
                    for k, t, o, h, _, at, x, _ in mine], "rule_practice")
        split = [simple.halves(cases[k], o, x) for k, t, o, _, _, _, x, _ in mine if t and x is not None]
        if split:
            early, kept = (sum(x) / len(split) for x in zip(*split))
            ui.section("Does selling half early help?", f"The average half, over {len(split)} trade{'s' if len(split) > 1 else ''} where you sold half")
            ui.table([{"": "The half you sold on the way", "Made": (pounds(early), early)}, {"": "The half you kept", "Made": (pounds(kept), kept)}], tones=("Made",))
            ui.source("If the half you kept does better, you're taking profit too soon. Give it about 20 trades, because one huge winner can swing it.")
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
    ui.section("What if you got out when the steam ran out?", f"The {steam['trades']} trades in the game. Out at the first out-of-steam reading, and not back in")
    won = steam["steam"] > steam["rule"] and steam["beats"] >= .95
    ui.result("Passed." if won else "Failed.", f"It made {ui.money(steam['steam'])}, and the rule made {ui.money(steam['rule'])}.", "up" if won else "down")
    ui.table([{"": "Trades that made money", "Out of steam": f"{steam['won']:.0%}", "The rule": f"{steam['rule_won']:.0%}"},
              {"": "Worst trade", "Out of steam": ui.money(steam["worst"]), "The rule": ui.money(steam["rule_worst"])},
              {"": "Made by the best five trades", "Out of steam": ui.money(steam["best5"]), "The rule": ui.money(steam["rule_best5"])}])
    ui.read(f"It got a better price on {steam['better']:.0%} of the trades it left early, and the worst loss was smaller. But big winners stop for a rest on the way, "
            "and it got out of those too. So treat out of steam as a reason to look harder, not an order to get out.")
    ui.section("Would other settings do better?", "Total made, by how far it looks back and where the line is")
    names = {21: "A month", 63: "3 months", 126: "6 months", 252: "A year"}
    got = {(o["lookback"], o["line"]): o["total"] for o in test["others"]}
    ui.table([{"Looks back": names[k], **{f"Line {x:g}": (ui.short(got[k, x]), got[k, x]) for x in simple.TRY_LINES}} for k in simple.TRY_LOOKBACKS],
             tones=tuple(f"Line {x:g}" for x in simple.TRY_LINES))
    ui.source("All of them made money, which is encouraging, but none of the others was checked against luck. Picking the best one afterwards would be "
              "fooling ourselves, so the rule keeps the settings we wrote down first: a year, and a line of 0.5.")
    ui.source("It failed the first years, so 2015 onwards wasn't tested. Yahoo joins one futures contract to the next without adjusting for the gap, "
              "so some of this profit wouldn't be real. That matters most for natural gas and live cattle.")
