"""The trading account page: set it up, lock it in, then trade each kind of market next to the rule."""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from algo_lab import paper, simple

from . import feeds, live, store, ui

S = st.session_state
SIGNALS = 21                                    # a year, on average since 2021, at lines of 0.5 and 0.65
ABOUT = {"Commodities": "13 futures markets, from gold to live cattle", "Equities": "Six share indexes, across the US, Europe and Japan",
         "Shares": "Single companies, a pharma fund and a biotech fund. News can move these a long way overnight",
         "Bonds": "These are prices, so buying means you think yields will fall, and selling means you think they'll rise"}


def clock() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


def save(key: str = "paper"):
    user = S.get("username")
    if user and not store.save_user(user, key, S[key]):
        st.warning("That didn't save to your account. It'll still count until you close this page.")


def money(x: float) -> str:
    """To the penny when it's small, because on a small pot the pennies matter."""
    size = f"{abs(x):,.2f}" if abs(x) < 100 else f"{abs(x):,.0f}"
    return f"{'-' if x < 0 and float(size.replace(',', '')) else ''}£{size}"


def gain(x: float) -> tuple[str, float]:
    return ("+" if x > 0.004 else "") + money(x), x


def months(target: float) -> str:
    n = target / simple.WORTH
    return f"{n:g} normal month{'' if n == 1 else 's'}" if n else "Off"


def says(r: dict) -> tuple[str, float]:
    return "BUY" if r["side"] > 0 else "SELL", r["side"]


def hours(ticker: str) -> str:
    """When it trades, if that isn't nearly all day."""
    if ticker.endswith("=F"):
        return ""
    return " This one trades from 8am to 4:30pm." if ticker.endswith(".L") else " This one only trades in the daytime." if "." in ticker else " This one trades from 2:30pm to 9pm, UK time."


def order(market: str, side: float, took: bool, **own):
    S["paper"]["orders"].append({"market": market, "side": side, "made": clock().isoformat(), "took": took, "half": None, "out": None, **own})
    save()
    st.rerun()


@st.fragment(run_every="60s")
def show():
    """Runs by itself every minute while the page is open."""
    account, now = S.get("paper"), clock()
    markets = live.paper_markets(paper.tickers(account if paper.locked(account) else draft()), now)
    if not markets:
        ui.read("Prices didn't load, so there's nothing to show. Try again in a few minutes. Nothing you've saved is lost.")
        return
    if paper.locked(account):
        running(account, markets, now)
    else:
        setup(markets)


# ── Before you lock it in ──────────────────────────────────────────────────

def draft() -> dict:
    """The settings on the sliders. They start from your last account, or from the practice game."""
    if "paper_draft" not in S:
        line, cut, target = (*S.get("rule_settings", [simple.LINE, simple.CUT, 0]), 0)[:3]
        S["paper_draft"] = {"pot": 10_000, "fee": 2.0, "risk": paper.RISK, "line": line, "cut": cut, "target": target, "extra": {}}
        if S.get("paper"):
            S["paper_draft"] |= {k: S["paper"][k] for k in S["paper_draft"] if k in S["paper"]}
    return S["paper_draft"]


def slider(name: str, label: str, options: list, show, tip: str):
    d, key = draft(), f"paper_set_{name}"
    if key not in S:
        S[key] = d[name]
    d[name] = st.select_slider(label, options, format_func=show, help=tip, key=key)


def setup(markets: dict):
    d = draft()
    ui.section("Set it up", "Change these as much as you like. Nothing starts until you lock them in")
    if not S.get("username"):
        st.warning("Sign in before you start. As a guest, the account is gone as soon as you close this page.")
    slider("pot", "Your pot", paper.POTS, lambda x: f"£{x:,}", "How much fake money you start with.")
    slider("risk", "How big each trade is, as a share of your pot", paper.RISKS, lambda x: f"{x:.2%}",
           "What a normal month's move makes or loses you on one trade. Every trade is sized to match, so a calm bond and a wild commodity count the same.")
    slider("fee", "Fee every time you trade", paper.FEES, lambda x: f"£{x:.0f}", "Paid when you get in, when you sell half and when you get out.")
    slider("line", "How big a move causes a signal", simple.LINES, lambda x: f"{x:.2f}", "1.00 is a normal year's move. Lower gives more signals, sooner. Higher gives fewer, later.")
    slider("cut", "How slow counts as out of steam, as a share of the usual pace", simple.CUTS, lambda x: f"{x:.0%}",
           "0% means the move has stopped. Higher warns you sooner. Below 0% waits until it's going backwards.")
    slider("target", "Take profit automatically", simple.PROFITS, months, "Gets you out of the whole trade once you're up this much at a closing price.")
    worth = paper.normal_month_worth(d)
    ui.strip([("A normal month", money(worth), "made or lost, per trade"), ("Take profit", money(d["target"] / simple.WORTH * worth) if d["target"] else "Off", "per trade"),
              ("Rule's worst fall", money(-paper.WORST * worth), "commodities before 2015", "down")])
    if paper.WORST * worth > .6 * d["pot"]:
        ui.read(f"At this size, that worst fall would have taken {paper.WORST * worth / d['pot']:.0%} of your pot. With equities and bonds as well, you'd have more on at once.")

    ui.section("What the rule says today", "This changes as you move the sliders")
    kind = st.segmented_control("Kind", list(paper.KINDS), default="Commodities", label_visibility="collapsed", key="paper_preview") or "Commodities"
    readings = {m: simple.now(markets[m].daily, m, d["line"], d["cut"]) for m in paper.markets_in(d)[kind] if m in markets}
    ui.table([{"Market": m, "Rule says": says(r), "Momentum": f"{r['strength']:+.2f}", "Steam": r["steam"], "Since": f"{r['since']:%d %b %Y}"} for m, r in readings.items()],
             left=("Rule says", "Steam", "Since"), tones=("Rule says",), hide=("Since",))
    if kind == "Shares" and d["extra"]:
        keep = st.multiselect("Shares you added last time", list(d["extra"]), default=list(d["extra"]), key="paper_keep")
        if len(keep) < len(d["extra"]):
            d["extra"] = {m: x for m, x in d["extra"].items() if m in keep}
            st.rerun()

    ui.section("Lock it in", "After this, the settings can't change until you end the simulation")
    if st.button("Lock in and start", type="primary", key="paper_lock"):
        S["paper"] = paper.open_account(d["pot"], d["fee"], d["line"], d["cut"], d["target"], clock(), len(S.get("paper_past") or []) + 1, d["risk"], d["extra"])
        save()
        st.rerun()
    ui.source("You and the rule start together with the same pot. It takes every trade, and you take the ones you want. You can also make trades of your own. On top of the fee, each trade pays the gap between "
              f"buying and selling prices, and {paper.HOLDING:.0%} a year for holding a position, which is a guess at a typical cost.")
    past()


# ── Once it's locked ───────────────────────────────────────────────────────

def running(account: dict, markets: dict, now: pd.Timestamp):
    readings = {m: simple.now(x.daily, m, account["line"], account["cut"]) for m, x in markets.items()}
    r = paper.results(markets, account, now)
    if r["changed"]:
        save()
    view = st.segmented_control("Section", ["Overview", *paper.KINDS], default="Overview", label_visibility="collapsed", key="paper_view") or "Overview"
    if r["missing"]:
        st.warning(f"Prices for {', '.join(r['missing'])} didn't load, so those trades are missing from the totals right now.")
    if view == "Overview":
        overview(account, r, markets, readings)
    else:
        one_kind(view, account, r, markets, readings)


def overview(account: dict, r: dict, markets: dict, readings: dict):
    pot, opened = account["pot"], pd.Timestamp(account["opened"])
    ui.section("How you're doing", f"Started {opened:%d %B %Y} with £{pot:,}" + (f". Simulation {account['attempt']}" if account["attempt"] > 1 else ""))
    percent, judged = lambda x: f"{(x / pot - 1) * 100:+.2f}%", r["picks"] + pot - r["rule"]
    ui.strip([("You", money(r["you"]), percent(r["you"]), ui.tone(round(r["you"] - pot, 2))), ("The rule", money(r["rule"]), percent(r["rule"]), ui.tone(round(r["rule"] - pot, 2))),
              ("Your judgement", gain(judged)[0], "your picks, less the rule", ui.tone(round(judged, 2))), ("Your own ideas", gain(r["own"])[0], "made so far", ui.tone(round(r["own"], 2))),
              ("Costs so far", money(r["costs"]), f"the rule {money(r['rule_costs'])}")])
    if any(t["path"] is not None for t in r["rule_trades"]):            # nothing to draw until the first price comes in
        frame = r["curves"].rename(columns={"you": "You", "rule": "The rule"})
        frame.index = frame.index.tz_convert("Europe/London").tz_localize(None)
        ui.chart(ui.lines(frame, [ui.BLUE, ui.MUTED], fmt=",.2f"), 240, key="paper_curve")
    waiting = paper.undecided(readings, account)
    ui.table([{"Made so far": k["kind"], "Your picks": gain(k["picks"]), "Own ideas": gain(k["own"]), "The rule": gain(k["rule"]),
               "To decide": str(sum(paper.kind_of(m) == k["kind"] for m in waiting))} for k in paper.by_kind(r)], tones=("Your picks", "Own ideas", "The rule"), hide=("To decide",))
    ui.read(f"{len(waiting)} trade{'s' if len(waiting) != 1 else ''} waiting for you. Open a section at the top to take or skip them." if waiting else
            f"Nothing to decide right now. A new one shows up when the rule changes its mind, about {SIGNALS} times a year across all {len(markets)} markets.")
    newest = max(x.marks().index[-1] for x in markets.values())
    ui.source(f"Newest price: {newest.tz_convert('Europe/London'):%A %d %B, %H:%M}. " + ("Updates every minute while this page is open, about ten minutes behind the market."
              if clock() - newest < pd.Timedelta(hours=1) else "The markets look shut right now. Most open late on Sunday evening and close on Friday evening, UK time."))

    own = [t for t in r["yours"] if t.get("own")]
    if own:
        ui.section("Your own ideas", "After every cost so far. The rule had no say in these")
        ui.table([trade_row(t) for t in reversed(own)], left=("Side", "Status"), tones=("Made",), hide=("Size", "Costs"))
        for t in reversed(own):
            ui.source(f"{t['market']}, {pd.Timestamp(t['made']):%d %b}: {t['why']}")
    took = [t for t in r["yours"] if t["took"] and not t.get("own")]
    if took:
        ui.section("Your picks from the rule's trades", "After every cost so far")
        ui.table([trade_row(t) for t in reversed(took)], left=("Side", "Status"), tones=("Made",), hide=("Size", "Costs"))

    ui.section("Your settings", "Locked until you end the simulation")
    target = account["target"]
    ui.table([{"Setting": "How big a move causes a signal", "Locked at": f"{account['line']:.2f}"}, {"Setting": "Out of steam", "Locked at": f"{account['cut']:.0%} of the usual pace"},
              {"Setting": "Take profit", "Locked at": money(target / simple.WORTH * paper.normal_month_worth(account)) if target else "Off"},
              {"Setting": "A normal month on each trade", "Locked at": money(paper.normal_month_worth(account))}, {"Setting": "Fee every time you trade", "Locked at": money(account["fee"])}])
    end(account, r)
    past()
    ui.source("This is practice money, and nothing here places a real trade. Prices are from Yahoo Finance and can jump when one futures contract moves to the next. Real "
              "contracts come in fixed sizes that are often far bigger than these. FTSE 100, DAX, UK gilts and company bonds are funds that follow them. Changes in the exchange rate aren't counted.")
    ui.source("The rule was only ever tested on commodities, and it failed. We haven't tested it on equities, shares or bonds, so treat those as an experiment.")


def trade_row(t: dict) -> dict:
    return {"Market": t["market"], "Side": "Bought" if t["side"] > 0 else "Sold", "Status": t.get("half") if t["status"] == "Open" and t.get("half") else t["status"],
            "Made": "" if t["path"] is None else gain(t["profit"]), "Size": money(t["size"]) if t["path"] is not None else "", "Costs": money(t["costs"])}


def one_kind(kind: str, account: dict, r: dict, markets: dict, readings: dict):
    names = [m for m in paper.markets_in(account)[kind] if m in markets]
    if not names:
        ui.section(kind)
        ui.read("Prices for these didn't load. Try again in a few minutes.")
        return
    ui.section(kind, ABOUT[kind])
    total = next(k for k in paper.by_kind(r) if k["kind"] == kind)
    at = {m: paper.standing(m, readings[m], account, r) for m in names}
    waiting = [m for m in names if at[m][0] == "Your call"]
    ui.strip([("Your picks", gain(total["picks"])[0], "made so far", ui.tone(round(total["picks"], 2))), ("Own ideas", gain(total["own"])[0], "made so far", ui.tone(round(total["own"], 2))),
              ("The rule", gain(total["rule"])[0], "made so far", ui.tone(round(total["rule"], 2))), ("To decide", str(len(waiting)), f"of {len(names)}")])

    def made(trades, m):
        mine = [t["profit"] for t in trades if t["market"] == m and t["path"] is not None]
        return gain(sum(mine)) if mine else ""
    you = lambda m: at[m][0] + (" + own" if at[m][0] not in ("Your call", "Skipped") else ", own") if paper.own_idea(m, r) else at[m][0]
    ui.table([{"Market": m, "Rule says": says(readings[m]), "You": you(m), "You made": made(r["yours"], m), "Rule made": made(r["rule_trades"], m),
               "Momentum": f"{readings[m]['strength']:+.2f}", "Steam": readings[m]["steam"]} for m in names],
             left=("Rule says", "You", "Steam"), tones=("Rule says", "You made", "Rule made"), hide=("Rule made", "Momentum", "Steam"))

    ui.section("Pick a market")
    pick = st.pills("Market", names, default=(waiting or names)[0], label_visibility="collapsed", key=f"paper_pick_{kind}")
    if pick:
        one_market(pick, account, markets[pick], readings[pick], *at[pick])
        own_view(pick, account, markets[pick], paper.own_idea(pick, r))
    if kind == "Shares":
        add_share(account)


def one_market(name: str, account: dict, market: paper.Market, r: dict, state: str, t: dict | None):
    new = r["since"] >= pd.Timestamp(account["opened"]).tz_localize(None).normalize()
    ui.result(says(r)[0], f"{name}. " + (f"New signal on {r['since']:%d %B}." if new else f"The rule has been in this since {r['since']:%d %B %Y}"
                                         + (", so you'd be joining late." if t is None else ".")), "up" if r["side"] > 0 else "down")
    price, now = market.daily.tail(simple.BEFORE), market.marks()                       # a year of closes, ending with the price right now
    price.loc[now.index[-1].tz_localize(None)] = now.iloc[-1]
    ui.chart(ui.lines(pd.DataFrame({name: price}), [ui.INK]), 220, legend=False, key="paper_price")
    ui.strip([("Over a year", f"{r['momentum']:+.1f}%", "price", ui.tone(r["momentum"])), ("Steam", r["steam"], "for the rule's side"),
              ("Pace now", f"{r['pace']:+.1f}%", "a month"), ("Usual pace", f"{r['usual']:+.1f}%", "a month")])
    if t is not None and t["path"] is not None:
        ui.section("Your trade", "Closed" if state == "Out" else "Closes by itself if the rule changes its mind")
        figures(t)

    a, b, _ = st.columns([1, 1, 3])
    if state == "Your call":
        if a.button("Take it", type="primary", key="paper_take"):
            order(name, r["side"], True)
        if b.button("Skip it", key="paper_skip"):
            order(name, r["side"], False)
    elif state in ("Skipped", "Out"):
        if a.button("Take it after all" if state == "Skipped" else "Get back in", key="paper_take"):
            order(name, r["side"], True)
    elif state == "Getting out":
        ui.read("Your order to get out goes through at the next price.")
    else:
        leave(t, state, a, b, "paper")
    ui.source("Orders go through at the first price after you press. If the market's shut, that's when it next opens." + hours(paper.tickers(account)[name]))


def figures(t: dict):
    ui.strip([("Made", gain(t["profit"])[0], "after costs", ui.tone(round(t["profit"], 2))), ("Costs", money(t["costs"]), "so far"),
              ("Size", money(t["size"]), "bought" if t["side"] > 0 else "sold"), ("Got in", f"{t['in'][0].tz_convert('Europe/London'):%d %b, %H:%M}", f"at {t['in'][1]:,.2f}")])


def leave(t: dict, state: str, a, b, key: str):
    """The buttons for getting out of a trade that's on."""
    saved = next(o for o in S["paper"]["orders"] if o["market"] == t["market"] and o["made"] == t["made"] and bool(o.get("own")) == bool(t.get("own")))
    if a.button("Cancel" if state == "Order in" else "Get out", type="primary", key=f"{key}_out"):
        saved["out"] = clock().isoformat()
        save()
        st.rerun()
    if state == "In" and b.button("Sell half" if t["side"] > 0 else "Buy back half", key=f"{key}_half"):
        saved["half"] = clock().isoformat()
        save()
        st.rerun()


# ── Your own ideas ─────────────────────────────────────────────────────────

def own_view(name: str, account: dict, market: paper.Market, t: dict | None):
    ui.section("Your own view", "Trade it your way, whatever the rule says. Scored on its own")
    if t is not None:
        state = paper.state(t)
        words = ("BUY", "SELL") if state == "Order in" else ("BOUGHT", "SOLD")
        ui.result(words[0 if t["side"] > 0 else 1], t["why"], "up" if t["side"] > 0 else "down")
        if t["path"] is not None:
            figures(t)
        a, b, _ = st.columns([1, 1, 3])
        if state == "Getting out":
            ui.read("Your order to get out goes through at the next price.")
        else:
            leave(t, state, a, b, "own")
        ui.source("The rule won't close this one, so getting out is up to you" + (", unless it hits your take profit." if account["target"] else "."))
        return
    with st.form(f"own_{name}", border=False):
        side = st.radio("Which way?", ["Buy", "Sell"], horizontal=True, key=f"own_side_{name}")
        why = st.text_input("Why?", max_chars=280, placeholder="What do you know, and why isn't it in the price yet?", key=f"own_why_{name}")
        if st.form_submit_button("Trade my view"):
            if len(why.split()) < 3:
                st.warning("Write why first. A few words is enough.")
            else:
                order(name, 1.0 if side == "Buy" else -1.0, True, own=True, why=" ".join(why.split()))
    size = paper.normal_month_worth(account) / simple.normal_month(market.daily)[-1]
    worst = float(market.daily.pct_change().tail(simple.LOOKBACK).abs().max())
    ui.source(f"It'd be about {money(size)}, so the two fees are {2 * account['fee'] / size:.1%} of it. Its biggest move in a day over the last year was {worst:.0%}, "
              f"and a move like that would be worth {money(size * worst)} at that size.")


def add_share(account: dict):
    extra = account.setdefault("extra", {})
    with st.expander("Add a share"):
        if len(extra) >= paper.MOST_ADDED:
            ui.read(f"You've added {paper.MOST_ADDED}, which is the most it takes.")
            return
        with st.form("paper_add", border=False):
            code = st.text_input("Its code on Yahoo Finance", max_chars=12, placeholder="PFE, or BP.L for London", key="paper_code").strip().upper()
            pressed = st.form_submit_button("Add it")
        ui.source("You and the rule both get it from the moment you add it. It stays until you end the simulation.")
        if pressed:
            name, problem = new_share(code, account)
            if problem:
                st.warning(problem)
            else:
                extra[name] = {"ticker": code, "added": clock().isoformat()}
                save()
                st.rerun()


def new_share(code: str, account: dict) -> tuple[str, str]:
    """Its name, or what's wrong with it."""
    have = paper.tickers(account)
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]*", code):
        return "", "That doesn't look like a share code. It's letters and numbers, like PFE."
    if code in have.values():
        return "", "That one's already in here."
    name, problem = feeds.share(code)
    if problem:
        return "", problem
    try:
        prices = feeds.yahoo([code], "max")
    except Exception:
        prices = pd.DataFrame()
    if code not in prices or prices[code].count() < live.ENOUGH_DAYS:
        return "", "It needs about two and a half years of prices, and Yahoo doesn't have that many for this one."
    return (name if name not in have else f"{name} ({code})"), ""


# ── Ending it ──────────────────────────────────────────────────────────────

def end(account: dict, r: dict):
    with st.expander("End the simulation"):
        ui.read("This closes the account for good and unlocks the sliders. The result is kept below with its settings, as long as at least one of your trades went through.")
        if st.checkbox("Yes, end it", key="paper_sure") and st.button("End the simulation", key="paper_end"):
            kept = paper.record(account, r, clock())
            if kept:
                S["paper_past"] = [*(S.get("paper_past") or []), kept]
                save("paper_past")
            S["paper"] = None
            S["paper_draft"] = {k: account.get(k, paper.RISK) for k in ("pot", "fee", "risk", "line", "cut", "target")} | {"extra": account.get("extra") or {}}
            save()
            st.rerun()


def past():
    old = S.get("paper_past") or []
    if not old:
        return
    ui.section("Past simulations", "Newest first")
    grew = lambda p, who: (f"{(p[who] / p['pot'] - 1) * 100:+.2f}%", p[who] - p["pot"])
    ui.table([{"Ended": f"{pd.Timestamp(p['ended']):%d %b %Y}", "Signal": f"{p['line']:.2f}", "Steam": f"{p['cut']:.0%}", "You": grew(p, "you"), "The rule": grew(p, "rule"),
               "Days": str((pd.Timestamp(p["ended"]) - pd.Timestamp(p["opened"])).days), "Own ideas": gain(p.get("own", 0.0)), "Trades": str(p["trades"]), "Pot": f"£{p['pot']:,}", "Size": f"{p['risk']:.2%}",
               "Take profit": months(p["target"])} for p in reversed(old)], tones=("You", "The rule", "Own ideas"), hide=("Days", "Own ideas", "Trades", "Pot", "Size", "Take profit"))
    ui.source("The more settings you try, the more likely one looks good by luck.")
