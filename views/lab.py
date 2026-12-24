import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from algo_lab import lab, running
from terminal import feeds, live, ui

S = st.session_state
data = live.lab_data()

ui.page("Algo lab", f"Practice money since {running.FROZEN.day} {running.FROZEN:%b %Y}")
ui.read("Every idea so far, in one place. The best version of each runs live at the top. Below, change any setting and see straight away how it "
        "would have done and where it falls short.")

# ── Running live ───────────────────────────────────────────────────────────

ui.section("Running live", "Profit so far, % of the amount traded, after costs. Practice money")
gilts, treasuries, _, sonia = live.rates()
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

# ── Try it yourself ────────────────────────────────────────────────────────

ui.section("Try it yourself")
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
    st.stop()

j = lab.judge(result, tries, costs)
found = lab.checks(j, idea.unit)
wrong = [c for c in found if not c["ok"]]
ui.result("Clears the bar." if not wrong else f"Falls short on {len(wrong)} of {len(found)}.",
          "Every check passed, so this one has earned a go at the sealed years." if not wrong else f"The first problem: {wrong[0]['why'][0].lower()}"
          f"{wrong[0]['why'][1:]}.", "down" if wrong else "up")
ui.strip([(f"Average {idea.trade}", f"{j['average']:+.2f}{idea.unit}", "after costs", ui.tone(j["average"])),
          ("Made money", f"{j['won']:.0%}", f"of {j['trades']:,} trades"),
          ("Worst run", f"{j['worst_fall']:.0f}{idea.unit}", "losses added up"),
          ("Versions tried", f"{tries}", f"{len(seen)} by you just now")])

ui.section("Where it falls short", "Six things a good idea should do")
ui.table([{"Check": c["check"], "": ("Yes" if c["ok"] else "No", 1 if c["ok"] else -1), "Why": c["why"]} for c in found], left=("Why",), tones=("",))
ui.source("The more versions you try, the easier it is for one to look good by luck. So the bar gets harder each time, and it already counts the ones "
          "we tried before. Changing costs doesn't count as a try.")

ui.section("How it would have gone", f"Profit added up, {idea.unit}, with the same amount in every {idea.trade}. The bars are each year")
lines = {"This version": j["total"].groupby(level=0).last()}
if chosen != best:
    lines["Our best version"] = lab.net(lab.run(name, data, best).trades, costs).cumsum().groupby(level=0).last()
ui.chart(ui.lines(pd.DataFrame(lines).sort_index().ffill(), [ui.BLUE, ui.MUTED], fmt=".1f", suffix=idea.unit), 280, key="lab_total")
by_year = j["by_year"]
fig = go.Figure(go.Bar(x=by_year.index, y=by_year, marker_color=np.where(by_year >= 0, ui.BLUE, ui.ORANGE), name="Year",
                       hovertemplate=f"%{{y:+.1f}}{idea.unit}<extra></extra>"))
fig.update_xaxes(dtick=2)
fig.update_layout(bargap=0.35)
ui.chart(fig, 170, legend=False, key="lab_years")
ui.source(f"{idea.note} Sealed, and not shown here: {idea.sealed[0].lower() + idea.sealed[1:] if idea.sealed[0] != 'U' else idea.sealed} "
          "Random versions make the same number of trades at random times, before costs.")

def put_back():
    for key, setting in idea.settings.items():
        S[f"lab_{name}_{key}"] = setting.best


if chosen != best:
    st.button("Put our best version back", on_click=put_back)
