import json
from datetime import datetime

import pandas as pd
import streamlit as st

from algo_lab import contracts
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


def name(idea):
    """Buy Gold, or Buy Gold (Apr 27) once it's in a real contract."""
    word, year = contracts.month(idea["contract"]).split() if idea.get("contract") else ("", "")
    return f"{idea['direction'].title()} {idea['asset']}" + (f" ({word[:3]} {year[2:]})" if word else "")


def page_for(idea):
    """The market's own page, if it has one."""
    return next((n for n, t in IDEA_ASSETS.items() if t == ticker(idea)), None)


def level(x):
    """Two decimals for big prices and four figures for small ones, without spare zeros."""
    return f"{round(x, 2):,.10g}" if abs(x) >= 50 else f"{x:,.4g}"


def try_or_none(work, *args):
    try:
        return work(*args)
    except Exception:
        return None


def real(idea):
    """An older commodity idea as it would be in its real contract, checked up to today. None if there aren't prices for it."""
    t = ticker(idea)
    fresh = I.pinned(idea, t, live.contract_bars, live.bars(t, idea["date"][:10]))
    return fresh and I.score_contract(fresh, t, live.contract_bars, today, live.last_price)


today = pd.Timestamp.now().normalize()
updated, unscored, offers, mistakes = [], [], [], []
for idea in S["trade_ideas"]:
    t = ticker(idea)
    if idea["status"] == "Open" and t:
        try:
            if idea.get("contract"):
                idea = I.score_contract(idea, t, live.contract_bars, today, live.last_price)
            else:
                old = I.score(idea, live.bars(t, idea["date"][:10]))
                new = try_or_none(real, idea) if t in contracts.LISTED else None
                # if the two disagree about whether it has closed, it stays open until you choose
                idea = idea if new and new["status"] != old["status"] else old
                if new:
                    offers.append((idea, old, new))
        except Exception:
            unscored.append(idea["asset"])
    elif t in contracts.LISTED and idea.get("closed") and not idea.get("contract") and not idea.get("kept_closed"):
        back = try_or_none(I.reopened, idea, t, live.contract_bars, live.bars(t, idea["date"][:10]))
        if back:
            mistakes.append((idea, back))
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


def swap(changes):
    """Put new versions of some ideas in place of the old ones, by id."""
    S["trade_ideas"] = [changes.get(i["id"], i) for i in S["trade_ideas"]]
    save()
    st.rerun()


def outcome(idea):
    return (f"Open, {idea['pnl_pct']:+.2f}%" if idea["status"] == "Open" else f"{'Won' if 'Won' in idea['status'] else 'Lost'}, {idea['pnl_pct']:+.2f}%", idea["pnl_pct"])


if offers:
    ui.section("Your commodity ideas can now follow one real contract", "Nothing changes until you press the button")
    ui.read("Until now these used whichever delivery month Yahoo showed. When it moved on to the next month, the price could jump past your stop or target without the market moving.")
    ui.table([{"Idea": name(new), "Now": outcome(old), "Real contract": outcome(new)} for _, old, new in offers], tones=("Now", "Real contract"))
    if any(old["status"] != new["status"] for _, old, new in offers):
        ui.source("Where the two disagree about whether an idea has closed, it stays open below until you choose.")
    ui.source("If an idea was written down in a different month, its entry, stop and target move by the gap between the two, so each stays the same % away.")
    if st.button("Follow the real contracts", type="primary", key="ideas_follow"):
        swap({idea["id"]: new for idea, _, new in offers})

if mistakes:
    ui.section("These may have closed by mistake", "The real contract hadn't reached your stop or target by then")
    for idea, back in mistakes:
        ui.read(f"{name(idea)}, added {idea['date'][:10]}, was marked {'Won' if 'Won' in idea['status'] else 'Lost'} on {idea['closed']}. In the {contracts.month(back['contract'])} contract it was still open.")
        with st.container(horizontal=True):
            if st.button("Reopen it", key=f"reopen_{idea['id']}"):
                swap({idea["id"]: back})
            if st.button("Leave it closed", key=f"leave_{idea['id']}"):
                swap({idea["id"]: idea | {"kept_closed": True}})
    ui.source("A reopened idea is then checked against everything since, so it can close again straight away.")

open_ideas = [i for i in updated if i["status"] == "Open"]
if open_ideas:
    ui.section("Open")
    ui.tap_table([{"Idea": name(i), "Now": (f"{i['pnl_pct']:+.2f}%", i["pnl_pct"]),
               "Entry": level(i['entry_price']), "Last": level(i['current_price']) if i.get("current_price") else "",
               "Target": level(i['target']), "Stop": level(i['stop']), "Reward / risk": f"{i['risk_reward']:.1f}",
               "Added": i["date"][:10], "Horizon": i["horizon"] + (" (passed)" if I.past_horizon(i) else "")} for i in open_ideas],
             [page_for(i) for i in open_ideas], key="ideas_open", tones=("Now",), left=("Horizon",), hide=("Reward / risk", "Added"))
    for i in open_ideas:
        if i.get("first"):
            was = i["first"]
            ui.source(f"{name(i)}: entry {level(was['entry_price'])}, target {level(was['target'])} and stop {level(was['stop'])} when you added it"
                      + (f", in {contracts.month(was['contract'])}" if was["contract"] else "") + ". They've moved with the contract, so each is the same % away.")

ui.section("New idea")
a, b, c = st.columns(3)
asset = a.selectbox("Market", list(IDEA_ASSETS))
direction = b.radio("Direction", ["BUY", "SELL"], horizontal=True, format_func=str.title)
horizon = c.selectbox("Time horizon", list(I.HORIZON_DAYS), index=2)
contract = contracts.held_on(IDEA_ASSETS[asset], today) if IDEA_ASSETS[asset] in contracts.LISTED else ""
last = try_or_none(live.last_price, contract or IDEA_ASSETS[asset])
sign, start = (1 if direction == "BUY" else -1), last or 100.0
places = 2 if start >= 50 else 4
with st.form("idea", clear_on_submit=False):
    ui.source((f"Last price {last:,.{places}f}." if last else "No live price for this market. Type your own entry.")
              + (f" This is the {contracts.month(contract)} contract, so use its prices. The idea moves to the next month by itself on {contracts.after(IDEA_ASSETS[asset], contract)[0]:%d %B}." if contract else ""))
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
                "tag": "Macro", "risk_reward": I.risk_reward(entry, target, stop), "status": "Open", "pnl_pct": 0.0}
                | ({"contract": contract} if contract else {}))
            save()
            st.rerun()

closed = [i for i in updated if i["status"] != "Open"]
if closed:
    ui.section("Closed")
    ui.tap_table([{"Idea": name(i), "Result": "Won" if "Won" in i["status"] else "Lost",
               "Return": (f"{i['pnl_pct']:+.2f}%", i["pnl_pct"]), "R": f"{i['risk_reward'] if 'Won' in i['status'] else -1.0:+.1f}",
               "Added": i["date"][:10], "Closed": i.get("closed", "")} for i in reversed(closed)], [page_for(i) for i in reversed(closed)], key="ideas_closed", tones=("Return",), left=("Result",))

if updated:
    ui.section("Review one")
    chosen = st.selectbox("Idea", updated, format_func=lambda i: f"{name(i)}, {i['date'][:10]}")
    st.markdown(f"**Why:** {chosen['rationale']}".replace("$", "\\$"))
    if chosen.get("catalysts"):
        st.markdown(f"**Catalyst:** {chosen['catalysts']}".replace("$", "\\$"))
    ui.commentary("Challenge this idea", f"""You are a senior trader hearing this pitch from a junior. In under 170 words: the
strongest part, the weakest part, whether it really disagrees with what the market is pricing, and two questions you would
fire back. Be direct. Don't invent market data.
{name(chosen)} at {chosen['entry_price']}, target {chosen['target']}, stop {chosen['stop']},
reward to risk {chosen['risk_reward']}, horizon {chosen['horizon']}.
Why: {chosen['rationale']}
Catalyst: {chosen.get('catalysts') or 'none given'}""", f"review_{chosen['id']}")
    if st.button("Delete this idea"):
        S["trade_ideas"] = [i for i in S["trade_ideas"] if i is not chosen]
        save()
        st.rerun()
ui.source("An idea closes when a daily high or low reaches your stop or target. If both are hit in one day, it counts as a loss. Commodities are checked on one "
          "delivery month, and move to the next on a set day with their levels.")
