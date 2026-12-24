import json
from dataclasses import asdict

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from algo_lab import ask, lab, running
from terminal import adapt_box, ai, feeds, live, store, ui

S = st.session_state

ui.page("Algo lab", f"Practice money since {running.FROZEN.day} {running.FROZEN:%b %Y}")
ui.read("Type an idea in your own words and see how it would have done and where it falls short. The best version of each finished idea runs live "
        "at the bottom.")


def report(j: dict, unit: str, trade: str, tried_note: str, others: dict | None = None):
    """Everything the lab says about one backtest."""
    found = lab.checks(j, unit)
    wrong = [c for c in found if not c["ok"]]
    ui.result("Clears the bar." if not wrong else f"Falls short on {len(wrong)} of {len(found)}.",
              "It passes every check on the years we've seen." if not wrong else f"The first problem: {wrong[0]['why'][0].lower()}{wrong[0]['why'][1:]}.",
              "down" if wrong else "up")
    ui.strip([(f"Average {trade}", f"{j['average']:+.2f}{unit}", "after costs", ui.tone(j["average"])),
              ("Made money", f"{j['won']:.0%}", f"of {j['trades']:,} trades"),
              ("Worst run", f"{j['worst_fall']:.0f}{unit}", "losses added up"), ("Versions tried", f"{j['tries']}", tried_note)])
    ui.section("Where it falls short", "Six things a good idea should do")
    ui.table([{"Check": c["check"], "": ("Yes" if c["ok"] else "No", 1 if c["ok"] else -1), "Why": c["why"]} for c in found], left=("Why",), tones=("",))
    ui.source("The more you try, the easier it is for one to look good by luck. So the luck check gets harder every time.")
    ui.section("How it would have gone", f"Profit added up, {unit}, with the same amount in every {trade}. The bars are each year")
    lines = {"This version": j["total"].groupby(level=0).last()} | (others or {})
    ui.chart(ui.lines(pd.DataFrame(lines).sort_index().ffill(), [ui.BLUE, ui.MUTED], fmt=".1f", suffix=unit), 280, legend=len(lines) > 1, key="lab_total")
    by_year = j["by_year"]
    fig = go.Figure(go.Bar(x=by_year.index, y=by_year, marker_color=np.where(by_year >= 0, ui.BLUE, ui.ORANGE), name="Year",
                           hovertemplate=f"%{{y:+.1f}}{unit}<extra></extra>"))
    fig.update_layout(bargap=0.35)
    ui.chart(fig, 170, legend=False, key="lab_years")
    return not wrong


# ── Type an idea ───────────────────────────────────────────────────────────

def save_log():
    if S.get("username") and not store.save_user(S["username"], "lab_log", S["lab_log"]):
        st.warning("That didn't save to your account. It'll still count until you close this page.")


def use_example():
    if S.get("lab_example"):
        S["lab_text"] = S["lab_example"]
        S["lab_run"], S["lab_ai"] = S["lab_text"], None


def typed():
    S.setdefault("lab_log", [])                 # every idea tried: what it says, how it did, and its one go at the sealed years
    with st.form("lab_form", border=False):
        text = st.text_input("What do you want to test?", key="lab_text", max_chars=300, placeholder="Buy gold when the dollar falls 2% in a week, hold for a month")
        if st.form_submit_button("Test it", type="primary"):
            S["lab_run"], S["lab_ai"] = text, None
    st.pills("Or tap one to start from", ask.EXAMPLES, key="lab_example", on_change=use_example)
    with st.expander("What you can use"):
        ui.table([{"": a, "Say things like": b} for a, b in ask.BLOCKS], left=("Say things like",))
    text = S.get("lab_run")
    if not text:
        return tried()
    reading = S.get("lab_ai") or ask.read(text)
    if not reading.rule:
        ui.result("I didn't get all of that.", " ".join(reading.problems))
        if ai.ready() and not S.get("lab_ai") and st.button("Let the AI have a go at reading it"):
            try:
                with st.spinner("Reading"):
                    S["lab_ai"] = ask.from_ai(ai.ask(ask.ai_prompt(text), 400, as_json=True))
                st.rerun()
            except ai.Unavailable as e:
                st.warning(str(e))
        return tried()
    rule = reading.rule
    ui.section("What I'm testing")
    ui.read(rule.says())
    ui.source(" ".join([*reading.assumed, "The AI read this one, so check it's what you meant." if S.get("lab_ai") else "Not what you meant? Reword it above."]))
    series, dates = live.ask_data()
    missing = {rule.market, *(w.market for w in rule.when if w.market)} - set(series)
    if missing:
        ui.read(f"Prices for {' and '.join(sorted(missing))} didn't load. Try again in a few minutes.")
        return tried()
    unit, result = ask.BY_NAME[rule.market].unit, ask.backtest(rule, series, dates)
    if len(result.trades) < lab.FEWEST:
        ui.read(f"That only happened {len(result.trades)} time{'s' if len(result.trades) != 1 else ''} up to 2019, which is too few to say anything. "
                "Try making the trigger smaller.")
        return tried()
    entry = next((e for e in S["lab_log"] if e["says"] == rule.says()), None)
    if entry is None:
        entry = {"says": rule.says(), "unit": unit, "sealed": None}
        S["lab_log"].append(entry)
        new = True
    else:
        new = False
    j = lab.judge(result, len(S["lab_log"]))
    entry |= {"average": round(j["average"], 3), "passed": sum(c["ok"] for c in lab.checks(j, unit))}
    if new:
        save_log()
    clear = report(j, unit, "trade", "different ideas typed here")
    ui.source(f"{result.trades.index[0]:%B %Y} to {result.trades.index[-1]:%B %Y}. One trade at a time. Bonds leave out interest, shares leave out dividends, "
              "and commodity prices jump a little when one contract rolls into the next.")
    sealed(rule, entry, clear, series, dates, unit)
    ui.section("Test it going forward", "On prices that haven't happened yet, which is the one test you can't fit to the past")
    adapt_box.button("Typed", json.dumps(asdict(rule)), rule.says(), unit)
    tried()


def sealed(rule, entry, clear, series, dates, unit):
    """2020 onwards. Only opened for an idea that clears every check, and only once."""
    ui.section("The sealed years", "2020 onwards")
    done = entry["sealed"]
    if done:
        ui.result("Passed." if done["passed"] else "Failed.", f"From 2020 it made {done['average']:+.2f}{unit} a trade over {done['trades']} trades. It beat "
                  f"{done['beats']:.0%} of random picks, with a {done['luck']:.0%} chance of being luck.", "up" if done["passed"] else "down")
        ui.source("To pass, it needs to make money, beat 95% of random picks and have under a 5% chance of being luck. That was its one go, so changing "
                  "the idea a bit and trying again wouldn't be fair.")
    elif ask.seen_before(rule):
        ui.read("We've already looked at auctions after 2019, so those years can't be a fair test for this one.")
    elif not clear:
        ui.read("These stay shut until an idea passes all six checks. They're the only fair test left, so they're worth protecting.")
    elif st.button("Give it its one go at 2020 onwards"):
        entry["sealed"] = ask.sealed_test(rule, series, dates)
        save_log()
        st.rerun()


def tried():
    log = S["lab_log"]
    if log:
        ui.section("What you've tried", "Newest first")
        ui.table([{"Idea": e["says"], "Average": (f"{e['average']:+.2f}{e['unit']}", e["average"]), "Checks": f"{e['passed']} of 6",
                   "Sealed years": "-" if not e["sealed"] else "Passed" if e["sealed"]["passed"] else "Failed"} for e in reversed(log[-20:])],
                 tones=("Average",), hide=("Sealed years",))
        if not S.get("username"):
            ui.source("You're a guest, so this list disappears when you close the page. Sign in to keep it.")


# ── The finished ideas ─────────────────────────────────────────────────────

def finished():
    data = live.lab_data()
    ready = [n for n in lab.IDEAS if n not in ("Levels", "Momentum") or "history" in data]
    name = st.segmented_control("Idea", ready, default="Crowd", label_visibility="collapsed", key="lab_idea") or "Crowd"
    idea = lab.IDEAS[name]
    ui.read(idea.question)
    chosen, columns = {}, st.columns(3)
    for k, (key, setting) in enumerate(idea.settings.items()):
        chosen[key] = columns[k % 3].selectbox(setting.label, setting.options, index=setting.options.index(setting.best), key=f"lab_{name}_{key}",
                                               format_func=lambda x, s=setting: str(s.show.get(x, x)))
    costs = lab.COSTS[columns[len(idea.settings) % 3].selectbox("Costs", list(lab.COSTS), index=1, key=f"lab_{name}_costs")]

    best = {k: s.best for k, s in idea.settings.items()}
    seen = S.setdefault("lab_tried", {}).setdefault(name, set())
    if chosen != best:
        seen.add(tuple(chosen.values()))
    tries = idea.tried + len(seen)
    result = lab.run(name, data, chosen)

    if len(result.trades) < lab.FEWEST:
        ui.read(f"Only {len(result.trades)} trades with these settings, which is too few to say anything. Try loosening one.")
        return

    j = lab.judge(result, tries, costs)
    others = {"Our best version": lab.net(lab.run(name, data, best).trades, costs).cumsum().groupby(level=0).last()} if chosen != best else None
    report(j, idea.unit, idea.trade, f"{len(seen)} by you just now", others)
    ui.source(f"{idea.note} Sealed, and not shown here: {idea.sealed[0].lower() + idea.sealed[1:] if idea.sealed[0] != 'U' else idea.sealed} "
              "Random versions make the same number of trades at random times, before costs.")

    def put_back():
        for key, setting in idea.settings.items():
            S[f"lab_{name}_{key}"] = setting.best

    if chosen != best:
        st.button("Put our best version back", on_click=put_back)


ui.section("Test an idea")
view = st.segmented_control("View", ["Type an idea", "Finished ideas"], default="Type an idea", label_visibility="collapsed", key="lab_view")
if view == "Finished ideas":
    finished()
else:
    typed()

# ── Running live ───────────────────────────────────────────────────────────

ui.section("Running live", "Profit so far, % of the amount traded, after costs. Practice money")
data, (gilts, treasuries, _, sonia) = live.lab_data(), live.rates()
funds, calendar = live.auction_inputs()
overnight = pd.concat([data["sonia"], sonia[sonia.index > data["sonia"].index[-1]]]) if len(sonia) else data["sonia"]
crowds = feeds.crowd_live()
books = {"Crowd": running.crowd_book(crowds["best"]), "Trend": running.trend_book(gilts, overnight), "Auctions": running.auctions_book(treasuries, funds, calendar)}
if "history" in data:
    books |= {"Levels": running.levels_book(data["commodities"], data["mix"]), "Momentum": running.momentum_book(data["history"], feeds.news_dates())}


def best_version(idea: lab.Idea) -> str:
    return ", ".join(str(s.show.get(s.best, s.best)) for s in idea.settings.values())


rows = []
for name in lab.IDEAS:
    b = books.get(name)
    if b:
        rows.append({"Idea": name, "Now": b["doing"], "Trades": f"{b['closed'] + b['open']}",
                     "Profit": (f"{b['profit']:+.2f}%" if b["closed"] + b["open"] else "-", b["profit"])})
    else:
        rows.append({"Idea": name, "Now": "Prices didn't load", "Trades": "-", "Profit": "-"})
ui.table(rows, left=("Now",), tones=("Profit",), hide=("Trades",))
ui.source("None of these passed their tests, so expect about nothing. They were frozen on the day, to see what happens on data nobody has seen. "
          f"Crowd is updated every weekday after the US close, and has US shares to {pd.Timestamp(crowds['newest']):%d %B}.")

adapt_box.running()
