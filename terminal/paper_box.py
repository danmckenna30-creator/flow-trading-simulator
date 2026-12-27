"""The fake money account on the Live tab of "You vs the rule"."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from algo_lab import paper, simple

from . import live, store, ui

S = st.session_state
SIGNALS = 13                                    # a year, on average since 2021, at lines of 0.5 and 0.65
DAYTIME = {"FTSE 100", "DAX", "UK gilts"}


def clock() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


def save():
    user = S.get("username")
    if user and not store.save_user(user, "paper", S["paper"]):
        st.warning("That didn't save to your account. It'll still count until you close this page.")


def money(x: float) -> str:
    """To the penny when it's small, because on a small pot the pennies matter."""
    size = f"{abs(x):,.2f}" if abs(x) < 100 else f"{abs(x):,.0f}"
    return f"{'-' if x < 0 and float(size.replace(',', '')) else ''}£{size}"


def gain(x: float) -> tuple[str, float]:
    return ("+" if x > 0.004 else "") + money(x), x


def order(market: str, side: float, took: bool):
    S["paper"]["orders"].append({"market": market, "side": side, "made": clock().isoformat(), "took": took, "half": None, "out": None})
    save()
    st.rerun()


def show(line: float, cut: float, target: float):
    if S.get("paper"):
        running()
    else:
        opening(line, cut, target)


@st.fragment(run_every="60s")
def running():
    """Runs by itself every minute while the page is open."""
    account, now = S["paper"], clock()
    if not account:
        return
    markets = live.paper_markets(paper.MARKETS, now)
    if not markets:
        ui.section("Your fake money account")
        ui.read("Prices didn't load, so there's nothing to show. Try again in a few minutes. Nothing you've saved is lost.")
        return
    readings = {m: simple.now(x.daily, m, account["line"], account["cut"]) for m, x in markets.items()}
    r = paper.results(markets, account, now)
    if r["changed"]:
        save()
    summary(account, r, markets)
    decide(markets, readings, account)
    trades(markets, readings, r)
    watching(readings, account)
    restart(account)


def opening(line: float, cut: float, target: float):
    ui.section("Open a fake money account", "It moves with the real markets, next to one where the rule takes every trade")
    ui.read(f"It'll use the settings on your sliders: a signal at {line:.2f}, out of steam at {cut:.0%}, and take profit {'at ' + ui.money(target) if target else 'off'}. "
            "They lock when you open it. To change them first, use the sliders at the bottom of the Practice tab.")
    if not S.get("username"):
        st.warning("Sign in before you open it. As a guest, the account is gone as soon as you close this page.")
    with st.form("open_paper", border=False):
        pot = st.select_slider("Your pot", paper.POTS, 10_000, format_func=lambda x: f"£{x:,}")
        fee = st.select_slider("Fee every time you trade", paper.FEES, 2.0, format_func=lambda x: f"£{x:.0f}")
        if st.form_submit_button("Open the account", type="primary"):
            S["paper"] = paper.open_account(pot, fee, line, cut, target, clock(), S.get("paper_attempt", 1))
            save()
            st.rerun()
    ui.source("Each trade is sized so a normal month's move is worth 0.25% of your pot, so £25 on £10,000. A take profit is scaled down to match. On top of the fee, it "
              f"charges the gap between buying and selling prices, and {paper.HOLDING:.0%} a year for holding a position, which is a guess at a typical cost.")


def summary(account: dict, r: dict, markets: dict):
    pot, opened = account["pot"], pd.Timestamp(account["opened"])
    ui.section("Your fake money account", f"Opened {opened:%d %B %Y} with £{pot:,}" + (f". Attempt {account['attempt']}" if account["attempt"] > 1 else ""))
    percent = lambda x: f"{(x / pot - 1) * 100:+.2f}%"
    ui.strip([("You", money(r["you"]), percent(r["you"]), ui.tone(round(r["you"] - pot, 2))), ("The rule", money(r["rule"]), percent(r["rule"]), ui.tone(round(r["rule"] - pot, 2))),
              ("Your judgement", gain(r["you"] - r["rule"])[0], "the gap", ui.tone(round(r["you"] - r["rule"], 2))), ("Costs so far", money(r["costs"]), f"the rule {money(r['rule_costs'])}")])
    if any(t["path"] is not None for t in r["rule_trades"]):            # nothing to draw until the first price comes in
        frame = r["curves"].rename(columns={"you": "You", "rule": "The rule"})
        frame.index = frame.index.tz_convert("Europe/London").tz_localize(None)
        ui.chart(ui.lines(frame, [ui.BLUE, ui.MUTED], fmt=",.2f"), 240, key="paper_curve")
        ui.table([{"Made so far": k["kind"], "You": gain(k["you"]), "The rule": gain(k["rule"])} for k in paper.by_kind(r)], tones=("You", "The rule"))
    newest = max(x.marks().index[-1] for x in markets.values())
    late = clock() - newest
    ui.source(f"Newest price: {newest.tz_convert('Europe/London'):%A %d %B, %H:%M}. " + ("Updates every minute while this page is open, about ten minutes behind the market."
              if late < pd.Timedelta(hours=1) else "The markets look shut right now. Most open late on Sunday evening and close on Friday evening, UK time."))
    if r["missing"]:
        st.warning(f"Prices for {', '.join(r['missing'])} didn't load, so those trades are missing from the totals right now.")


def facts(name: str, market: paper.Market, r: dict, key: str):
    """The last year of closes, ending with the price right now."""
    price, now = market.daily.tail(simple.BEFORE), market.marks()
    price.loc[now.index[-1].tz_localize(None)] = now.iloc[-1]
    ui.chart(ui.lines(pd.DataFrame({name: price}), [ui.INK]), 220, legend=False, key=key)
    ui.strip([("Over a year", f"{r['momentum']:+.1f}%", "price", ui.tone(r["momentum"])), ("Steam", r["steam"], "for the rule's side"),
              ("Pace now", f"{r['pace']:+.1f}%", "a month"), ("Usual pace", f"{r['usual']:+.1f}%", "a month")])


def decide(markets: dict, readings: dict, account: dict):
    waiting = paper.undecided(readings, account)
    ui.section("Your decision", f"{len(waiting)} waiting" if waiting else "")
    if not waiting:
        ui.read(f"Nothing to decide right now. A new one shows up here when the rule changes its mind, about {SIGNALS} times a year across all {len(paper.MARKETS)} markets.")
        return
    word = lambda m: "BUY" if readings[m]["side"] > 0 else "SELL"
    kinds = [k for k in paper.KINDS if any(paper.KIND[m] == k for m in waiting)]
    if len(kinds) > 1:
        kind = st.segmented_control("Kind", ["All", *kinds], default="All", label_visibility="collapsed", key="paper_kind")
        waiting = [m for m in waiting if kind not in kinds or paper.KIND[m] == kind]
    pick = st.selectbox("Trade", waiting, format_func=lambda m: f"{m}: {word(m)}", label_visibility="collapsed", key="paper_pick")
    r = readings[pick]
    new = r["since"] >= pd.Timestamp(account["opened"]).tz_localize(None).normalize()
    ui.result(word(pick), f"{pick}. " + (f"New signal on {r['since']:%d %B}." if new else f"The rule has been in this since {r['since']:%d %B %Y}, so you'd be joining late."),
              "up" if r["side"] > 0 else "down")
    facts(pick, markets[pick], r, "paper_facts")
    a, b, _ = st.columns([1, 1, 3])
    if a.button("Take it", type="primary", key="paper_take"):
        order(pick, r["side"], True)
    if b.button("Skip it", key="paper_skip"):
        order(pick, r["side"], False)
    ui.source("Goes through at the first price after you press. If the market's shut, that's when it next opens."
              + (" This one only trades in the daytime." if pick in DAYTIME else ""))
    if paper.KIND[pick] == "Bonds":
        ui.source("This is the bond's price, so buying it means you think yields will fall, and selling it means you think they'll rise.")


def trades(markets: dict, readings: dict, r: dict):
    took = [t for t in r["yours"] if t["took"]]
    if not took:
        return
    ui.section("Your trades", "After every cost so far")
    made = lambda t: "" if t["path"] is None else gain(t["profit"])
    ui.table([{"Market": t["market"], "Side": "Bought" if t["side"] > 0 else "Sold", "Status": t.get("half") if t["status"] == "Open" and t.get("half") else t["status"],
               "Made": made(t), "Costs": money(t["costs"])} for t in reversed(took)], left=("Side", "Status"), tones=("Made",), hide=("Costs",))
    going = {k: t for k, t in enumerate(r["yours"]) if t["took"] and t["status"] in ("Open", "Waiting for a price") and not t["out"]}
    if not going:
        return
    pick = st.selectbox("Look at a trade", list(going), format_func=lambda k: going[k]["market"], index=None, placeholder="Pick one to sell half or get out", key="paper_manage")
    if pick is None:
        return
    t, saved = going[pick], S["paper"]["orders"]
    saved = next(o for o in saved if o["market"] == t["market"] and o["made"] == t["made"])
    facts(t["market"], markets[t["market"]], readings[t["market"]], "paper_trade")
    a, b, _ = st.columns([1, 1, 3])
    if a.button("Get out" if t["status"] == "Open" else "Cancel or get out", type="primary", key="paper_out"):
        saved["out"] = clock().isoformat()
        save()
        st.rerun()
    if t["status"] == "Open" and not t["half"] and b.button("Sell half" if t["side"] > 0 else "Buy back half", key="paper_half"):
        saved["half"] = clock().isoformat()
        save()
        st.rerun()


def watching(readings: dict, account: dict):
    x = account["line"]
    ui.section("What the rule is watching", f"1.00 is a normal year's move. It buys at {x:.2f} and sells at -{x:.2f}, and in between it keeps what it has")
    away = lambda r: r["strength"] + x if r["side"] > 0 else x - r["strength"]
    ui.table([{"Market": r["market"], "Type": paper.KIND[r["market"]], "The rule has": "Bought" if r["side"] > 0 else "Sold", "Since": f"{r['since']:%d %b %Y}",
               "Over a year": (f"{r['momentum']:+.1f}%", r["momentum"]), "Momentum": f"{r['strength']:+.2f}", "Steam": r["steam"]} for r in sorted(readings.values(), key=away)],
             left=("Type", "The rule has", "Since", "Steam"), tones=("Over a year",), hide=("Type", "Since", "Over a year"))
    ui.source(f"The one closest to changing is at the top. The rule only changes its mind on closing prices, and these are to "
              f"{max(r['date'] for r in readings.values()):%d %B %Y}. Prices from Yahoo Finance.")
    ui.source("This is practice money, and nothing here places a real trade. Yahoo's prices can jump when one futures contract moves to the next, and real contracts come in "
              "fixed sizes that are often far bigger than these. FTSE 100, DAX and UK gilts are funds that follow them. Changes in the exchange rate aren't counted.")
    ui.source("The rule was only ever tested on commodities, and it failed. We haven't tested it on equities or bonds, so treat those as an experiment.")


def restart(account: dict):
    with st.expander("Start again"):
        ui.source("This closes the account for good and lets you open a new one. Your practice scores aren't touched.")
        if st.checkbox("Yes, close this account", key="paper_sure") and st.button("Close it"):
            S.update(paper=None, paper_attempt=account["attempt"] + 1)
            save()
            st.rerun()
