import json
from datetime import datetime

import streamlit as st

from terminal import ideas as I
from terminal import live, store, ui
from terminal.config import IDEA_ASSETS, OLD_IDEA_NAMES

S = st.session_state
S.setdefault("trade_ideas", [])
user = S.get("username")


def ticker(idea):
    return IDEA_ASSETS.get(idea["asset"]) or OLD_IDEA_NAMES.get(idea["asset"])


def save():
    """Write to the sheet only when something changed."""
    text = json.dumps(S["trade_ideas"], sort_keys=True)
    if user and S.get("ideas_saved") != text:
        store.save_user(user, "trade_ideas", S["trade_ideas"])
        S["ideas_saved"] = text


updated, unscored = [], []
for idea in S["trade_ideas"]:
    if idea["status"] == "Open" and ticker(idea):
        try:
            idea = I.score(idea, live.bars(ticker(idea), idea["date"][:10]))
        except Exception:
            unscored.append(idea["asset"])
    updated.append(idea)
S["trade_ideas"] = updated
save()

stats = I.summary(updated)
ui.page("Trade ideas", f"{stats['open']} open, {stats['won']} won, {stats['lost']} lost" if updated else "")
if updated:
    ui.read((f"The average closed idea made {stats['average_r']:+.2f}R, where 1R is what you risked."
               if stats["average_r"] is not None else "Nothing has closed yet."))
else:
    ui.read("Write down the call, the levels and the reason before the market moves. Every idea is then scored against real "
            "daily highs and lows.")
if not user:
    ui.source("You're a guest, so ideas disappear when you close this page. Sign in to keep them.")
if unscored:
    st.warning(f"Couldn't load prices for {', '.join(sorted(set(unscored)))}, so those ideas haven't been updated.")

open_ideas = [i for i in updated if i["status"] == "Open"]
if open_ideas:
    ui.section("Open")
    ui.table([{"Idea": f"{i['direction'].title()} {i['asset']}", "Now": (f"{i['pnl_pct']:+.2f}%", i["pnl_pct"]),
               "Entry": f"{i['entry_price']:,g}", "Last": f"{i['current_price']:,g}" if i.get("current_price") else "",
               "Target": f"{i['target']:,g}", "Stop": f"{i['stop']:,g}", "Reward / risk": f"{i['risk_reward']:.1f}",
               "Added": i["date"][:10], "Horizon": i["horizon"] + (" (passed)" if I.past_horizon(i) else "")} for i in open_ideas],
             tones=("Now",), left=("Horizon",), hide=("Reward / risk", "Added"))

ui.section("New idea")
a, b, c = st.columns(3)
asset = a.selectbox("Market", list(IDEA_ASSETS))
direction = b.radio("Direction", ["BUY", "SELL"], horizontal=True, format_func=str.title)
horizon = c.selectbox("Time horizon", list(I.HORIZON_DAYS), index=2)
try:
    last = live.last_price(IDEA_ASSETS[asset])
except Exception:
    last = None
sign, start = (1 if direction == "BUY" else -1), last or 100.0
places = 2 if start >= 50 else 4
with st.form("idea", clear_on_submit=False):
    ui.source(f"Last price {last:,.{places}f}." if last else "No live price for this market. Type your own entry.")
    a, b, c = st.columns(3)
    key = f"{asset}_{direction}"
    entry = a.number_input("Entry", value=round(start, places), format=f"%.{places}f", min_value=0.0, key=f"e_{key}")
    target = b.number_input("Target", value=round(start * (1 + 0.04 * sign), places), format=f"%.{places}f", min_value=0.0, key=f"t_{key}")
    stop = c.number_input("Stop", value=round(start * (1 - 0.02 * sign), places), format=f"%.{places}f", min_value=0.0, key=f"s_{key}")
    why = st.text_area("Why is the price wrong?", max_chars=1500, key=f"w_{key}",
                       placeholder="What the market is pricing, what you think instead, and why the gap closes.")
    catalyst = st.text_input("What proves you right, and when?", max_chars=300, key=f"c_{key}",
                             placeholder="For example: UK CPI on the 20th")
    if st.form_submit_button("Add idea", type="primary"):
        problem = I.check_levels(direction, entry, target, stop) or (None if why.strip() else "Say why the price is wrong.")
        if problem:
            st.error(problem)
        else:
            S["trade_ideas"].append({
                "id": max([i["id"] for i in updated], default=0) + 1, "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "asset": asset, "direction": direction, "horizon": horizon, "entry_price": entry, "target": target,
                "stop": stop, "current_price": last or entry, "rationale": why.strip(), "catalysts": catalyst.strip(),
                "tag": "Macro", "risk_reward": I.risk_reward(entry, target, stop), "status": "Open", "pnl_pct": 0.0})
            save()
            st.rerun()

closed = [i for i in updated if i["status"] != "Open"]
if closed:
    ui.section("Closed")
    ui.table([{"Idea": f"{i['direction'].title()} {i['asset']}", "Result": "Won" if "Won" in i["status"] else "Lost",
               "Return": (f"{i['pnl_pct']:+.2f}%", i["pnl_pct"]), "R": f"{i['risk_reward'] if 'Won' in i['status'] else -1.0:+.1f}",
               "Added": i["date"][:10], "Closed": i.get("closed", "")} for i in reversed(closed)], tones=("Return",), left=("Result",))

if updated:
    ui.section("Review one")
    chosen = st.selectbox("Idea", updated, format_func=lambda i: f"{i['direction'].title()} {i['asset']}, {i['date'][:10]}")
    st.markdown(f"**Why:** {chosen['rationale']}".replace("$", "\\$"))
    if chosen.get("catalysts"):
        st.markdown(f"**Catalyst:** {chosen['catalysts']}".replace("$", "\\$"))
    ui.commentary("Challenge this idea", f"""You are a senior trader hearing this pitch from a junior. In under 170 words: the
strongest part, the weakest part, whether it really disagrees with what the market is pricing, and two questions you would
fire back. Be direct. Don't invent market data.
{chosen['direction']} {chosen['asset']} at {chosen['entry_price']}, target {chosen['target']}, stop {chosen['stop']},
reward to risk {chosen['risk_reward']}, horizon {chosen['horizon']}.
Why: {chosen['rationale']}
Catalyst: {chosen.get('catalysts') or 'none given'}""", f"review_{chosen['id']}")
    if st.button("Delete this idea"):
        S["trade_ideas"] = [i for i in S["trade_ideas"] if i is not chosen]
        save()
        st.rerun()
ui.source("An idea closes when a daily high or low reaches your stop or target. If both are hit in one day, it counts as a loss.")
