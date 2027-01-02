"""The trading account page: set it up, lock it in, then trade each kind of market next to the rule."""
from __future__ import annotations

import json
import re

import pandas as pd
import streamlit as st

from algo_lab import analysts, contracts, health, movers, paper, simple, speed, stage

from . import feeds, live, store, ui

S = st.session_state
SHOWN, FIRST, MOST_PAST = 25, 6, 12              # rows for big movers, trades waiting on the overview, and past signals
ENOUGH_STOPPED = 30                             # trades the recheck has to change before its score means much
SIGNALS = 21                                    # a year, on average since 2021, at lines of 0.5 and 0.65
BEFORE = json.loads((feeds.DATA / "simple_test.json").read_text())["build"]["ratio"]             # the rule's Sharpe ratio in its test
ONE = {"Commodities": "Commodity", "Equities": "Equity", "Bonds": "Bond"}
ABOUT = {"Commodities": "13 futures markets, from gold to live cattle", "Equities": "Companies, and the indexes they're in. News can move a single company a long way overnight",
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
    return "BUY" if r["side"] > 0 else "SELL" if r["side"] < 0 else "Nothing yet", r["side"]


def hours(ticker: str) -> str:
    """When it trades, if that isn't nearly all day."""
    if ticker.endswith("=F"):
        return ""
    return " This one trades from 8am to 4:30pm." if ticker.endswith(".L") else " This one only trades in the daytime." if "." in ticker else " This one trades from 2:30pm to 9pm, UK time."


def order(market: str, side: float, took: bool, ticker: str = "", size: float = 1.0, **own):
    """ticker is for a share that isn't in the account yet. The rule only joins you in it if you're taking the rule's trade."""
    if ticker:
        paper.add(S["paper"], market, ticker, clock(), rule=not own)
    S["paper"]["orders"].append({"market": market, "side": side, "made": clock().isoformat(), "took": took, "half": None, "out": None, "size": size, **own})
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
        running(account, paper.ready(markets, account), now)
    else:
        if gone := sorted(set(paper.tickers(draft())) - set(markets)):
            ui.source(f"Not loading right now: {', '.join(gone)}.")
        setup(markets)
    scroll()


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
    if st.query_params.get("market"):
        market_page(st.query_params["market"], d, None, markets, {m: paper.reading(m, x, d) for m, x in markets.items()})
        return
    ui.section("Set it up", "Change these as much as you like. Nothing starts until you lock them in")
    if not S.get("username"):
        st.warning("Sign in before you start. As a guest, the account is gone as soon as you close this page.")
    slider("pot", "Your pot", paper.POTS, lambda x: f"£{x:,}", "How much fake money you start with.")
    slider("risk", "How big a normal trade is, as a share of your pot", paper.RISKS, lambda x: f"{x:.2%}",
           "What a normal month's move makes or loses you on one trade. Every trade is sized to match, so a calm bond and a wild commodity count the same. You can still go smaller or bigger on any one trade.")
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

    ui.section("What the rule says today", "This changes as you move the sliders. Tap one to open it")
    kind = choice("Kind", list(paper.KINDS), "paper_preview")
    group = {m: t for m, t in paper.markets_in(d)[kind].items() if m in markets}
    readings = {m: paper.reading(m, markets[m], d) for m in group}
    rows("setup", ["Market", "Rule says", "Momentum", "Since"], [(t, m, [rule_word(readings[m]), momentum_word(readings[m]), (f"{readings[m]['since']:%d %b %y}" if readings[m]["side"] else "–", "quiet")]) for m, t in group.items()])
    if kind == "Equities" and d["extra"]:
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


# ── Getting around ─────────────────────────────────────────────────────────

def choice(label: str, options: list[str], key: str) -> str:
    """A row of options that's still where you left it after you've been to a market's page and back."""
    kept = f"{key}_kept"
    if S.get(key) not in options:
        S[key] = S.get(kept) if S.get(kept) in options else options[0]
    S[kept] = st.segmented_control(label, options, label_visibility="collapsed", key=key) or options[0]
    return S[kept]


def go(ticker: str, spot: str = ""):
    """Open a market's page. It's in the address, so the browser's back button works. spot is the row to come back to."""
    st.query_params["market"] = ticker
    S["paper_spot"] = spot


def back():
    if "market" in st.query_params:
        del st.query_params["market"]


def rows(where: str, heads: list[str], items: list[tuple[str, str, list]]):
    """A list where every row is a button that opens that market's page. items are (ticker, name, cells).

    A cell is text, or (text, tone), where tone is up, down, quiet or ask.
    """
    paint = {"up": "green", "down": "red", "quiet": "gray", "ask": "orange"}
    with st.container(key=f"rows{len(heads) - 1}_{where}", gap=None):
        ui.row_heads(heads)
        for ticker, name, cells in items:
            label = f"**{ui.plain(name)}**"
            for c in cells:
                text, tone = c if isinstance(c, tuple) else (c, "")
                label += f" :{paint[tone]}[{ui.plain(text)}]" if tone in paint else f" *{ui.plain(text)}*"
            spot = f"go_{where}_{re.sub(r'[^A-Za-z0-9]', '-', ticker)}"
            st.button(label, key=spot, type="tertiary", width="stretch", on_click=go, args=(ticker, spot))


PHONE_BACK = """if (window.parent !== window) {
  if (!window.marketBack) {
    window.marketBack = true;
    window.addEventListener('popstate', () => setTimeout(() => document.querySelector('.st-key-paper_back button')?.click(), 700));
  }
  history.pushState({market: 1}, '');
}"""


def moved(here: str, spot: str) -> str:
    """The script for when a page opens or closes: go to the top, or back to the same row.

    On the live site the app sits inside another page, so the phone's back button changes the address without telling the app.
    There, going back presses the Back button for you. The wait is so Streamlit has dealt with the address first.
    """
    if here:
        return "document.querySelector('[data-testid=\"stMain\"]')?.scrollTo(0, 0); " + PHONE_BACK
    return f"document.querySelector('.st-key-{spot}')?.scrollIntoView({{block: 'center'}})" if re.fullmatch(r"[\w-]+", spot) else ""


def scroll():
    """Go to the top when a page opens, and back to the same row after it."""
    here = st.query_params.get("market", "")
    if S.get("paper_here", "") == here:
        return
    S["paper_here"], S["paper_moves"] = here, S.get("paper_moves", 0) + 1              # counted so the browser sees a new script each time
    st.html(f"<script>/* {S['paper_moves']} */ setTimeout(() => {{ {moved(here, S.get('paper_spot') or '')} }}, 60)</script>", unsafe_allow_javascript=True)


# ── The search box ─────────────────────────────────────────────────────────

def everything(account: dict) -> dict[str, str]:
    """What the search box lists: every market in the account and every company on the nightly list, with its ticker."""
    mine = {ticker: name for name, ticker in paper.tickers(account).items()}
    names = {t: x["name"] for t, x in live.movers()["shares"].items()} | mine
    code = lambda t: "" if t.endswith("=F") else f" ({t})"
    return {n if n.endswith(f"({t})") else n + code(t): t for t, n in names.items()}


def searched(names: dict[str, str]):
    """Runs when something is picked or typed in the search box, which then empties itself."""
    text = (S.get("paper_search") or "").strip()
    S["paper_search"], S["paper_asked"] = None, None
    codes = {t.lower(): t for t in names.values()}
    like = [n for n in names if text.lower() in n.lower()]
    if text in names or text.lower() in codes:
        go(names.get(text) or codes[text.lower()])
    elif len(like) == 1:
        go(names[like[0]])
    elif text:
        S["paper_asked"] = text[:40]


def search(account: dict):
    names = everything(account)
    st.selectbox("Search", sorted(names, key=str.lower), index=None, placeholder="Search any market or company", label_visibility="collapsed", key="paper_search",
                 accept_new_options=True, on_change=searched, args=(names,))
    asked = S.get("paper_asked")
    if not asked or st.query_params.get("market"):
        return
    found = [(t, n) for n, t in names.items() if asked.lower() in n.lower()][:8]
    with st.spinner("Looking on Yahoo Finance"):
        more = [x for x in live.find(asked) if x[0] not in names.values()]
    if found or more:
        ui.section(f"Results for {asked}")
        rows("found", ["Company", "Listed in"], [(t, n, [("On the nightly list", "quiet")]) for t, n in found] + [(t, n, [(where, "quiet")]) for t, n, where in more])
    else:
        ui.read(f"Nothing found for {asked}. Try the company's full name, or its code on Yahoo Finance.")


# ── Once it's locked ───────────────────────────────────────────────────────

def running(account: dict, markets: dict, now: pd.Timestamp):
    readings = {m: paper.reading(m, x, account) for m, x in markets.items()}
    r = paper.results(markets, account, now)
    if r["changed"]:
        save()
    if r["missing"]:
        st.warning(f"Prices for {', '.join(r['missing'])} didn't load, so those trades are missing from the totals right now.")
    if st.query_params.get("market"):
        market_page(st.query_params["market"], account, r, markets, readings)
        return
    if not account.get("follow"):
        offer(account, markets, now)
    search(account)
    view = choice("Section", ["Overview", *paper.KINDS], "paper_view")
    if view == "Overview":
        overview(account, r, markets, readings)
    elif view == "Equities":
        equities(account, r, markets, readings)
    else:
        one_kind(view, account, r, markets, readings)


def offer(account: dict, markets: dict, now: pd.Timestamp):
    """For an account opened before trades followed real contracts: what would change, and the button that changes it."""
    ui.section("Futures trades can now follow one real contract", "Nothing changes until you press the button")
    ui.read("Until now your futures used whichever delivery month Yahoo showed, and it sometimes flips between two, which looked like profit or loss. Following a real contract, each trade "
            "stays in one month, then sells it and buys the next at that day's closing prices, like a real desk.")
    if any(m.lost for m in markets.values()):
        ui.source(f"Can't compare them yet, because contract prices didn't load for {', '.join(n for n, m in markets.items() if m.lost)}. Try again in a few minutes.")
        return
    old, new = paper.both_ways(markets, account, now)
    ui.table([{"": who, "Now": money(old[k]), "Following contracts": money(new[k]), "Change": gain(new[k] - old[k])} for who, k in (("You", "you"), ("The rule", "rule"))], tones=("Change",))
    pairs = [(a, b) for a, b in zip(old["yours"], new["yours"]) if a["took"] and paper.MARKETS.get(a["market"], "").endswith("=F") and paper.state(a) != "Out"]
    if pairs:
        ui.table([{"Your open futures": a["market"], "Now": gain(a["profit"]), "Following contracts": gain(b["profit"]), "Contract": contracts.month(b["contract"]) if b.get("contract") else "–"} for a, b in pairs],
                 left=("Contract",), tones=("Now", "Following contracts"))
    ui.source("Trades that have already finished stay exactly as they are. Open ones are priced again from when you got in. Each move to a new month costs 0.05% to sell and 0.05% to buy, with no fee. "
              "The rule's signals don't change. You can't switch back.")
    if st.button("Follow the real contracts", type="primary", key="paper_follow"):
        account["follow"] = clock().isoformat()
        save()
        st.rerun()


def overview(account: dict, r: dict, markets: dict, readings: dict):
    pot, opened, code = account["pot"], pd.Timestamp(account["opened"]), paper.tickers(account)
    ui.section("How you're doing", f"Started {opened:%d %B %Y} with £{pot:,}" + (f". Simulation {account['attempt']}" if account["attempt"] > 1 else ""))
    percent = lambda x: f"{(x / pot - 1) * 100:+.2f}%"
    ui.strip([("You", money(r["you"]), percent(r["you"]), ui.tone(round(r["you"] - pot, 2))), ("The rule", money(r["rule"]), percent(r["rule"]), ui.tone(round(r["rule"] - pot, 2)))])
    if any(t["path"] is not None for t in r["rule_trades"]):            # nothing to draw until the first price comes in
        frame = r["curves"].rename(columns={"you": "You", "rule": "The rule"})
        frame.index = frame.index.tz_convert("Europe/London").tz_localize(None)
        ui.chart(ui.lines(frame, [ui.BLUE, ui.MUTED], fmt=",.2f"), 220, key="paper_curve")

    risk_taken(r["sharpe"])
    look = paper.fading(readings, account, r)
    if look:
        ui.section("Worth another look", "You're in these with the rule, but the momentum behind them has gone. Checked after every daily close")
        rows("look", ["Market", "Momentum", "Since", "Made"], [(code[m], m, [momentum_word(readings[m]), (gone_on(readings[m], "%d %b %y"), "quiet"), made_cell(t)]) for m, t in look])
        ui.source("Tap one to see why. Would you still make this trade today? If not, that's a case for getting out. It's a prompt, not proof, because some moves do come back.")

    on = [t for t in r["yours"] if t["took"] and paper.state(t) != "Out"]
    if on:
        ui.section("Your open trades", "Tap one to see how it's going or get out")
        rows("open", ["Market", "Side", "Status", "Made"], [(code[t["market"]], t["market"], [side_word(t), paper.state(t) + (", own" if t.get("own") else ""), made_cell(t)]) for t in reversed(on)])

    waiting = paper.undecided(readings, account)
    ui.section("Waiting for you", "Trades the rule is in that you haven't taken or skipped. Newest first" if waiting else "")
    if waiting:
        rows("waiting", ["Market", "Rule says", "The move", "Since"], [(code[m], m, [rule_word(readings[m]), stage_word(readings[m], code[m]), (f"{readings[m]['since']:%d %b %y}", "quiet")]) for m in waiting[:FIRST]])
        ui.source("Early is new and steady. Riding it is still moving. Late has probably had most of its run. Turning is out of steam. Over means the year has gone against it.")
        if len(waiting) > FIRST:
            by = {k: sum(paper.kind_of(m) == k for m in waiting) for k in paper.KINDS}
            ui.source(f"{len(waiting)} altogether: " + ", ".join(f"{n} in {k}" for k, n in by.items() if n) + ". Open a section at the top to see them all.")
    else:
        ui.read(f"Nothing to decide right now. The usual {len(paper.MARKETS)} markets give about {SIGNALS} new signals a year, and there are always more in Equities, under Big movers.")

    done = [t for t in r["yours"] if t["took"] and paper.state(t) == "Out"]
    if done:
        ui.section("Finished trades")
        rows("done", ["Market", "Side", "Status", "Made"], [(code[t["market"]], t["market"], [side_word(t), t["status"] + (", own" if t.get("own") else ""), made_cell(t)]) for t in reversed(done)])

    ui.section("Where it came from", "Everything made so far, after costs")
    ui.table([{"Type": k["kind"], "Your picks": gain(k["picks"]), "Own ideas": gain(k["own"]), "The rule": gain(k["rule"])} for k in paper.by_kind(r)], tones=("Your picks", "Own ideas", "The rule"))
    ui.strip([("Your judgement", gain(r["judgement"])[0], "your picks at normal size, less the rule", ui.tone(round(r["judgement"], 2))),
              ("Your sizing", gain(r["sizing"])[0], "from going smaller or bigger", ui.tone(round(r["sizing"], 2))), ("Costs so far", money(r["costs"]), f"the rule {money(r['rule_costs'])}")])
    ui.section("Is the recheck worth listening to?", "What the rule has made, next to the same rule getting out once the momentum has gone")
    made = sum(t["profit"] for t in r["rule_trades"])
    ui.strip([("The rule", gain(made)[0], "as it is", ui.tone(round(made, 2))), ("With the recheck", gain(r["checked"])[0], f"{r['stopped']} trade{'' if r['stopped'] == 1 else 's'} left or skipped", ui.tone(round(r["checked"], 2)))])
    if r["stopped"] < ENOUGH_STOPPED:
        ui.source(f"Too early to tell. It needs to have changed at least {ENOUGH_STOPPED} trades before this means much.")
    ui.source(price_times(markets, clock()))

    past()
    target = account["target"]
    with st.expander("Your settings"):
        ui.table([{"Setting": "How big a move causes a signal", "Locked at": f"{account['line']:.2f}"}, {"Setting": "Out of steam", "Locked at": f"{account['cut']:.0%} of the usual pace"},
                  {"Setting": "Take profit", "Locked at": money(target / simple.WORTH * paper.normal_month_worth(account)) if target else "Off"},
                  {"Setting": "A normal month on a normal size trade", "Locked at": money(paper.normal_month_worth(account))}, {"Setting": "Fee every time you trade", "Locked at": money(account["fee"])}])
        ui.source("Locked until you end the simulation.")
    with st.expander("How this works"):
        ui.source("You and the rule started together with the same pot. It takes every trade in its markets, and you take the ones you want. You can also trade your own ideas, which are scored apart.")
        ui.source("This is practice money, and nothing here places a real trade. Prices are from Yahoo Finance and can jump when one futures contract moves to the next. Real "
                  "contracts come in fixed sizes that are often far bigger than these. FTSE 100, DAX, UK gilts and company bonds are funds that follow them. Changes in the exchange rate aren't counted.")
        ui.source("The rule failed its final test. On 48 markets from 2015 to 2026 it lost a little money, and random versions often did better. We haven't tested it on single companies.")
    end(account, r)


def risk_taken(s: dict):
    """Both Sharpe ratios, with how far off each could easily be."""
    you, rule = s["you"], s["rule"]
    ui.section("For the risk you took", "The Sharpe ratio: what you made, divided by how bumpy it was")
    left = paper.SHARPE_DAYS - rule["days"]
    if left > 0:
        ui.read(f"It needs {left} more trading day{'' if left == 1 else 's'} before there's enough to work one out.")
    else:
        cell = lambda x: (f"{x['sharpe']:.2f}", f"could be {x['low']:.1f} to {x['high']:.1f}", ui.tone(round(x["sharpe"], 2))) if x["sharpe"] is not None else ("–", "no trades yet", "")
        ui.strip([("You", *cell(you)), ("The rule", *cell(rule)), ("Before 2015", f"{BEFORE:.2f}", "the rule, commodities")])
        wait = lambda n: f"{n * 12:.0f} months" if n < 2 else f"{n:.0f} years" if n < 50 else "over 50 years"
        told = [f"{who} {wait(x['years'])}" for who, x in (("yours", you), ("the rule's", rule)) if x["years"] is not None]
        if all(x["sharpe"] is None or x["low"] <= 0 <= x["high"] for x in (you, rule)):
            ui.read("So far either could just be luck." + (f" At this pace it would take {' and '.join(told)} altogether to be sure it isn't." if told else ""))
    with st.expander("How to read a Sharpe ratio"):
        ui.source("It's the average day's gain divided by how much the days vary, scaled up to a year. Making £500 smoothly scores higher than making £500 on a rollercoaster. Above 0 is a profit, "
                  "shares have managed very roughly 0.4 to 0.6 over the long run, and keeping above 1 for years is rare.")
        ui.source("Days with nothing on still count. Interest isn't taken off. The range is where the real figure probably is, and it only narrows with the square root of time, so four times as long halves it.")


def where(r: dict, ticker: str) -> tuple[tuple[str, str], dict | None, dict | None]:
    """The stage a move is at and why, its shape, and its last big news. The news is None for anything that isn't on the nightly list."""
    listed = live.movers()["shares"].get(ticker)
    news = speed.clock(ticker, (listed.get("forecast") or {}).get("people"), listed.get("news"), r["side"], live.speeds(), r["date"]) if listed and "shape" in listed else None
    return stage.stage(r, r["shape"], news), r["shape"], news


STAGE = {stage.EARLY: "up", stage.RIDING: "", stage.LATE: "ask", stage.TURNING: "ask", stage.OVER: "down"}


def stage_word(r: dict, ticker: str) -> tuple[str, str]:
    if not r["side"]:
        return "–", "quiet"
    word = where(r, ticker)[0][0]
    return word + (", wild" if r["warning"] else ""), STAGE[word] or "quiet"


def side_word(t: dict) -> tuple[str, str]:
    waiting = paper.state(t) == "Order in"
    return ("Buy" if waiting else "Bought", "up") if t["side"] > 0 else ("Sell" if waiting else "Sold", "down")


def rule_word(r: dict) -> tuple[str, str]:
    if r.get("new"):
        return "Too new", "quiet"
    return says(r)[0] if r["side"] else "–", "up" if r["side"] > 0 else "down" if r["side"] else "quiet"


def momentum_word(r: dict) -> tuple[str, str]:
    return (r["health"], "ask" if r["health"] in (simple.GONE, simple.FLIPPED) else "quiet") if r["side"] else ("–", "quiet")


def gone_on(r: dict, how: str = "%d %B %Y") -> str:
    return f"{r['gone']:{how}}" if r["gone"] is not None else "–"


def made_cell(t: dict) -> tuple[str, str]:
    return (gain(t["profit"])[0], ui.tone(round(t["profit"], 2))) if t["path"] is not None else ("–", "quiet")


def equities(account: dict, r: dict, markets: dict, readings: dict):
    part = choice("Part", ["Big movers", "Your list", "Score"], "paper_equities")
    if part == "Your list":
        one_kind("Equities", account, r, markets, readings)
    elif part == "Score":
        analyst_score()
    else:
        big_movers(live.movers(), account)


def big_movers(data: dict, account: dict):
    shares, day = data["shares"], pd.Timestamp(data["date"])
    ui.section("Big movers", f"What the rule says about {len(shares):,} companies, after the close on {day:%A %d %B}. Tap one to open it")
    if len(pd.bdate_range(day, clock().tz_localize(None).normalize())) > 5:
        st.warning(f"This list hasn't updated since {day:%d %B}, so some signals might have changed. Prices are live once you open one.")
    a, b = st.columns(2)
    with a:
        way = choice("Side", ["Buy", "Sell"], "paper_way")
    with b:
        first = choice("Order", ["Biggest moves", "Newest signals"], "paper_order")
    S.setdefault("paper_backed", S.get("paper_backed_kept", False))
    S["paper_backed_kept"] = st.toggle("Only ones analysts back", key="paper_backed")
    found = movers.picked(shares, account["line"], account["cut"], 1 if way == "Buy" else -1, first == "Newest signals")
    if S["paper_backed_kept"]:
        found = [x for x in found if analysts.label(x.get("forecast"), x["side"]) == analysts.BACKED]
    if not found:
        ui.read("Nothing on this side right now.")
        return
    word = {analysts.BACKED: ("Backed", "up"), analysts.NOT: ("Not backed", "quiet"), analysts.NONE: ("No data", "quiet")}
    rows("movers", ["Company", "Over a year", "Since", "Analysts"], [(x["ticker"], x["name"], [(f"{x['year']:+.0f}%", ui.tone(x["year"])), (since(x["since"]), "quiet"),
                                                                      word[analysts.label(x.get("forecast"), x["side"])]]) for x in found[:SHOWN]])
    ui.source(f"The top {min(SHOWN, len(found))} of {len(found):,} the rule would {way.lower()}. " + ("These have already moved the most, so you'd be joining late, and with this many companies "
              "some get here by luck." if first == "Biggest moves" else "These crossed your signal line most recently, so you'd be joining early, but more of them will fizzle out."))


def since(day: str) -> str:
    return f"Pre {pd.Timestamp(day[1:]):%b %y}" if day[0] == "<" else f"{pd.Timestamp(day):%d %b %y}"


HEALTH = {health.SOON: f"It needs {health.WEEKS} weeks of finished signals first.", health.NORMAL: "New signals aren't doing worse than chance.",
          health.WATCH: "New signals have had a bad run over their first week. The one-month results don't back that up yet.",
          health.STRUGGLING: "New signals have been doing worse than picking companies at random, after a week and after a month."}


def rule_health(log: list[dict]):
    h = health.check(log)
    ui.section("Is the rule still working?", "A running tally of how new signals do in their first week, on every company")
    ui.result(f"{h['state']}.", HEALTH[h["state"]], {health.STRUGGLING: "down", health.WATCH: "ask"}.get(h["state"], ""))
    if h["weeks"] > 1:
        frame = pd.DataFrame({"Tally": h["tally"], "Alarm": h["line"]})
        ui.chart(ui.lines(frame, [ui.BLUE, ui.ORANGE], fmt=".1f"), 200, key="paper_health")
    ui.source(f"{h['weeks']} week{'' if h['weeks'] == 1 else 's'} so far. Bad weeks add to the tally and good ones take it down. If the rule had no edge at all, it would cross the line by luck about once every three years. "
              "It can only tell you the rule is doing badly, not that it's doing well.")


def compared(title: str, note: str, name: str, groups: dict, log: list[dict]):
    """How two kinds of signal have done, next to each other."""
    ui.section(title, note)
    result = lambda g, k: (f"{g[k]:+.1f}%", g[k]) if g[k] is not None else "Not yet"
    ui.table([{name: g["group"], "Signals": str(g["signals"]), "After 1 month": result(g, "m1"), "After 3 months": result(g, "m3"), "Done 3 months": str(g["m3_done"])} for g in analysts.score(log, groups)],
             tones=("After 1 month", "After 3 months"), hide=("Done 3 months",))
    if not analysts.ready(log, groups):
        ui.source(f"Too early to tell. It needs {analysts.WANTED} of each that have done three months.")


def news_speed(found: dict):
    if not found["groups"]:
        return
    ui.section("How fast does news get priced in?", f"Big news days since {pd.Timestamp(found['from']):%B %Y}, and how much further the share went the same way, against its market")
    ui.table([{"Companies": name, "News days": f"{g['news']:,}", "On the day": f"{g['first']:.1f}%", "Next month": (f"{g['curve'][speed.AFTER.index(20)]:+.1f}%", g["curve"][speed.AFTER.index(20)]),
               "Next 3 months": (f"{g['curve'][-1]:+.1f}%", g["curve"][-1]), "Priced in": "On the day" if not g["days"] else f"{g['days']} days"} for name, g in found["groups"].items()],
             left=("Priced in",), tones=("Next month", "Next 3 months"), hide=("News days", "Next month"))
    slow = [name for name, g in found["groups"].items() if g["slow"]]
    ui.read(f"News is slow to sink in for {' and '.join(map(companies_like, slow))}." if slow else
            "None of them kept going afterwards, even the ones fewer analysts watch. So once you've seen big news, you've probably missed it.")
    ui.source(f"A big news day is a move of more than three normal days against the market. Well covered means {speed.COVERED} or more analysts. To count as slow, a group has to keep going in both halves of the years. "
              "It can't see news that builds up slowly, and companies that have since failed aren't in it. Measured again about once a month.")


def analyst_score():
    log = live.signal_log()
    rule_health(log)
    ui.section("Do the backed ones do better?", "Every new signal on every company, with the label it had that night")
    result = lambda g, k: (f"{g[k]:+.1f}%", g[k]) if g[k] is not None else "Not yet"
    ui.table([{"Analysts": g["group"], "Signals": str(g["signals"]), "After 1 month": result(g, "m1"), "After 3 months": result(g, "m3"), "Done 3 months": str(g["m3_done"])}
              for g in analysts.score(log)], tones=("After 1 month", "After 3 months"), hide=("Done 3 months",))
    ui.read("There's enough here now to look at blending the two together." if analysts.ready(log) else
            f"It's too early to tell. Once {analysts.WANTED} backed and {analysts.WANTED} not backed signals have done three months, we can look at letting analysts change how big a move you need.")
    ui.source("The results are how much better each one did than the typical company in the same country, before costs. A SELL does well when it falls behind. It starts from the "
              f"next day's close, and uses the standard signal line of {simple.LINE:.2f}, whatever yours is locked at. Labels are saved the night a signal appears and never changed.")
    ui.source(f"Backed means the average forecast for next year's profit has moved more than {analysts.MOVED:.0f}% in 90 days, the same way as the signal, with at least {analysts.FEWEST} analysts.")
    compared("Do steady ones do better than jumpy ones?", "Jumpy means at least half of the last year's move came on a few big days", "The move", analysts.SHAPE, log)
    compared("Does it work better where fewer people are watching?", "By how many analysts cover the company", "Covered by", analysts.COVER, log)
    news_speed(live.speeds())


def one_kind(kind: str, account: dict, r: dict, markets: dict, readings: dict):
    group = {m: t for m, t in paper.markets_in(account)[kind].items() if m in markets}
    ui.section("Your list" if kind == "Equities" else kind, ABOUT[kind])
    if not group:
        ui.read("Prices for these didn't load. Try again in a few minutes.")
        return
    total = next(k for k in paper.by_kind(r) if k["kind"] == kind)
    at = {m: paper.standing(m, readings[m], account, r)[0] for m in group}
    waiting = sum(x == "Your call" for x in at.values())
    ui.strip([("You", gain(total["picks"] + total["own"])[0], "made so far", ui.tone(round(total["picks"] + total["own"], 2))), ("The rule", gain(total["rule"])[0], "made so far", ui.tone(round(total["rule"], 2))),
              ("To decide", str(waiting), f"of {len(group)}")])

    def you(m):
        if not paper.own_idea(m, r):
            return ("–", "quiet") if at[m] in ("No signal", "Own only") else (at[m], "ask" if at[m] == "Your call" else "quiet" if at[m] in ("Skipped", "Out") else "")
        return "Own idea" if at[m] in ("Own only", "Your call", "Skipped", "No signal", "Out") else f"{at[m]} + own"

    def made(m):
        mine = [t["profit"] for t in r["yours"] if t["market"] == m and t["path"] is not None]
        return (gain(sum(mine))[0], ui.tone(round(sum(mine), 2))) if mine else ("–", "quiet")
    rows(kind, ["Market", "Rule says", "You", "You made"], [(t, m, [rule_word(readings[m]), you(m), made(m)]) for m, t in group.items()])


# ── One market's page ──────────────────────────────────────────────────────

def market_page(ticker: str, account: dict, r: dict | None, markets: dict, readings: dict):
    """Everything about one market, whether or not it's in the account. r is None before the settings are locked."""
    st.button("Back", key="paper_back", icon=":material/arrow_back:", type="tertiary", on_click=back)
    ticker = ticker.upper()
    name = next((m for m, t in paper.tickers(account).items() if t == ticker), None)
    outside = name is None
    if outside:
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,14}", ticker):           # the address can be typed by anyone
            ui.read("That isn't a market. Go back and use the search box.")
            return
        listed = live.movers()["shares"].get(ticker)
        name, problem = (listed["name"], "") if listed else live.share(ticker)
        if problem:
            ui.read(problem)
            return
        if name in paper.tickers(account):                             # another company with the same name
            name = f"{name} ({ticker})"
    if name in markets:
        market, reading = markets[name], readings[name]
    else:
        with st.spinner("Loading its prices"):
            market = live.paper_markets({name: ticker}, clock()).get(name)
        if market is None:
            ui.read(f"{name} can't be shown right now. Either its prices didn't load, or it only just started trading. Try again later.")
            return
        reading = paper.reading(name, market, account)

    listed = live.movers()["shares"].get(ticker)
    in_index = listed["index"] if listed else ""
    real = market.held if market.held is not None and (r is None or account.get("follow")) else market       # what a trade here is priced at
    price = real.marks()
    last, before = float(price.iloc[-1]), real.daily[real.daily.index < price.index[-1].tz_localize(None).normalize()]
    same = None if real.contract else live.close_before(ticker, last, price.index[-1])                     # so a new delivery month isn't compared with the old one
    day = (last / (same or float(before.iloc[-1])) - 1) * 100
    ui.title(name, (f"{contracts.month(real.contract)} contract" if real.contract else ONE[paper.kind_of(name)]) if ticker.endswith("=F") else ticker + (f", in the {in_index}" if in_index else ""), f"{last:,.2f}", f"{day:+.2f}% on the day", ui.tone(round(day, 2)))
    if ticker.endswith("=F") and not real.bars.empty:
        ui.estimate(live.estimate(ticker, real.bars["Close"]), lambda v: f"{v:,.2f}")
    company = not (ticker in paper.MARKETS.values() and not listed)                 # indexes, funds and futures don't have profit forecasts
    forecast = (listed.get("forecast") if listed else live.forecast(ticker)) if company else None
    backed = analysts.label(forecast, reading["side"]) if company else None
    if market.new:
        ui.verdict("TOO NEW", f"Its prices only start on {market.daily.index[0]:%d %B %Y}. The rule needs about two and a half years of them, so it won't have a view until around {market.ready(paper.ENOUGH_DAYS):%B %Y}.", "", False)
    else:
        words, sure = summary(reading, backed)
        faded = {simple.GONE: ", momentum gone", simple.FLIPPED: ", momentum flipped"}.get(reading["health"], "") if reading["side"] else ""
        ui.verdict(says(reading)[0] + faded, words, "" if faded else "up" if reading["side"] > 0 else "down" if reading["side"] else "", sure)
        if reading["side"]:
            word, why = where(reading, ticker)[0]
            ui.section("Where are we in the move?")
            ui.result(f"{word}.", why, STAGE[word])
            if reading["warning"]:
                wild_warning(reading)

    signals = [] if market.new else simple.past(market.daily, account["line"])
    secret = paper.kind_of(name) == "Commodities"                      # NOTES.md, section 9: how these did since 2015 is locked
    year_ago = market.daily.index[-min(simple.LOOKBACK, len(market.daily))]
    mine = [t for t in r["yours"] if t["market"] == name and t["took"]] if r else []
    price_chart(market, [x for x in signals if x["since"] >= year_ago] if secret else signals, mine)
    move = lambda n: (float(price.iloc[-1]) / float(market.daily.iloc[-1 - n]) - 1) * 100 if len(market.daily) > n else None
    ui.strip([(label, f"{x:+.1f}%", "", ui.tone(round(x, 1))) for label, x in (("1 month", move(21)), ("3 months", move(63)), ("1 year", move(252)), ("5 years", move(1260)), ("Since start", move(len(market.daily) - 1) if market.new else None)) if x is not None], tight=True)

    if not market.new:
        ui.section("The checks")
        checks(reading, backed, forecast, *(where(reading, ticker)[1:] if reading["side"] else (None, None)), company)
    ui.section("Your move")
    if r is None:
        ui.read("Lock in your settings first, then you can trade this.")
    else:
        your_move(name, ticker, account, r, market, reading, outside)
    if mine:
        ui.section("Your trades in this", "Newest first")
        ui.table([{"Trade": ("Bought" if t["side"] > 0 else "Sold") + sized(t), "When": f"{pd.Timestamp(t['made']).tz_convert('Europe/London'):%d %b %y}", "Status": t["status"], "Made": gain(t["profit"]) if t["path"] is not None else "–",
                   "Why": t.get("why") or "The rule's signal"} for t in reversed(mine)], left=("When", "Status", "Why"), tones=("Made",), hide=("Status",))
    past_signals(signals, year_ago, secret)


def summary(r: dict, backed: str | None) -> tuple[str, bool]:
    """The checks in one sentence, and whether they all agree. It never changes the signal."""
    if not r["side"]:
        return "It hasn't moved enough for a signal since its prices started, so there's nothing to follow.", True
    way, state = "buy" if r["side"] > 0 else "sell", r.get("health", r["steam"])
    if state in (simple.GONE, simple.FLIPPED):
        moved = "fallen" if r["side"] > 0 else "risen"
        return (f"The rule still says {way}, but only because the price hasn't {moved} far enough to change its mind. It's {moved} over the last year"
                + (" and over the last three months, so both are now against this trade." if state == simple.FLIPPED else ", so the move behind this signal has gone.")), False
    doubts = [*(["the move has run out of steam"] if r["steam"] == simple.OUT else ["the move is slowing down"] if r["steam"] == simple.SLOWING else []),
              *(["analysts don't back it"] if backed == analysts.NOT else [])]
    if doubts:
        return f"The rule says {way}, but {' and '.join(doubts)}.", False
    return f"The rule says {way}, and the move is still going strong" + (", and analysts back it." if backed == analysts.BACKED else "."), True


def price_times(markets: dict, now: pd.Timestamp) -> str:
    """How old the prices are, for each kind, because futures arrive much later than shares."""
    groups = {}
    for name, x in markets.items():
        kind = "US futures" if paper.MARKETS.get(name, "").endswith("=F") else "shares and funds"
        groups.setdefault(kind, []).append(x.marks().index[-1])
    def said(at):
        at, today = at.tz_convert("Europe/London"), now.tz_convert("Europe/London")
        return f"{at:%H:%M}" if at.date() == today.date() else f"{at:%A %d %B at %H:%M}"

    text = "Newest prices, UK time: " + ", ".join(f"{kind} {said(max(at))}" for kind, at in groups.items()) + ". "
    if now - max(max(at) for at in groups.values()) > pd.Timedelta(hours=3):          # futures can be over an hour late, and stop for an hour a day
        return text + "The markets look shut right now. Most open late on Sunday evening and close on Friday evening, UK time."
    return text + "This page checks every minute. Shares are usually about ten minutes behind, but Yahoo can be over an hour late with futures. Each market's own page shows its time."


def price_chart(market: paper.Market, signals: list[dict], mine: list[dict]):
    spans = {"3 months": 63, "1 year": 252, "5 years": 1260, "All": len(market.daily)}
    if "paper_span" not in S and "paper_span_kept" not in S:
        S["paper_span"] = "1 year"
    span = spans[choice("How far back", list(spans), "paper_span")]
    price, now = market.daily.tail(span), market.marks()
    price.loc[now.index[-1].tz_localize(None)] = now.iloc[-1]                       # ends with the price right now
    line = price if len(price) < 1500 else pd.concat([price.iloc[:-1:5], price.iloc[-1:]])
    fig = ui.lines(pd.DataFrame({"Price": line}), [ui.INK], fmt=",.2f")
    for side, label, shape, colour in ((1, "Rule says buy", "triangle-up", ui.UP), (-1, "Rule says sell", "triangle-down", ui.DOWN)):
        hit = [x for x in signals if x["side"] == side and x["since"] >= price.index[0] and not x["vague"]]
        if hit:
            fig.add_scatter(x=[x["since"] for x in hit], y=[x["price"] for x in hit], name=label, mode="markers", marker=dict(symbol=shape, size=12, color=colour), hovertemplate="%{x|%d %b %Y}")
    local = lambda at: at.tz_convert("Europe/London").tz_localize(None)
    for label, shape, points in (("You got in", "circle", [t["in"] for t in mine if t["path"] is not None]), ("You got out", "x", [t["out"] for t in mine if t["path"] is not None and t["out"]])):
        points = [p for p in points if local(p[0]) >= price.index[0]]
        if points:
            fig.add_scatter(x=[local(p[0]) for p in points], y=[p[1] for p in points], name=label, mode="markers", marker=dict(symbol=shape, size=10, color=ui.BLUE), hovertemplate="%{x|%d %b %Y}")
    ui.chart(fig, 270, legend=len(fig.data) > 1, key="paper_price")
    ui.source(f"Newest price: {now.index[-1].tz_convert('Europe/London'):%A %d %B, %H:%M}, UK time.")


def ago(days: int) -> str:
    """Trading days, in words."""
    n, unit = (days, "day") if days < 10 else (round(days / 5), "week") if days < 45 else (round(days / 21), "month") if days < 480 else (round(days / 252), "year")
    return "at the last close" if days == 0 else f"{n} {unit}{'' if n == 1 else 's'} ago"


def wild_warning(r: dict):
    """What to do about a market that's moving far more than usual. It never stops you trading."""
    times = f"Volatility is {r['wild']:.1f} times normal"
    if r["warning"] == stage.CAREFUL:
        st.warning(f"Careful. {times}, so think about going smaller. It's going the signal's way at the moment.")
    else:
        st.warning(f"Don't trade this one right now. {times}, and the last three months are against the signal.")


def days(n: int) -> str:
    return f"{n} trading day{'' if n == 1 else 's'}"


def companies_like(group: str) -> str:
    """"US, less covered" as you'd say it."""
    country, cover = group.split(", ")
    return f"{country} companies with {'plenty of' if cover == 'well covered' else 'few'} analysts"


def news_words(news: dict) -> tuple[str, str, str, str]:
    """Whether a company's last big news is likely to be in its price already."""
    usual = "on the day" if not news["days"] else f"after about {days(news['days'])}"
    for_these = f"For {companies_like(news['group'])}, big news is usually in the price {usual}."
    if news["since"] is None:
        return "Is there big news to catch up with?", "No", f"It hasn't had a big news day in the last three months. {for_these}", ""
    when = "at the last close" if news["since"] == 0 else f"{days(news['since'])} ago"
    return ("Is its last big news priced in?", "Probably" if news["done"] else "Maybe not yet",
            f"That was {when}, and it went {'the same way as' if news['with'] else 'against'} the signal. {for_these}", "" if news["done"] else "up")


def checks(r: dict, backed: str | None, forecast: dict | None, shape: dict | None = None, news: dict | None = None, company: bool = False):
    if not r["side"]:
        ui.read("There's no signal to check yet.")
        return
    fresh = r["age"] <= simple.MONTH
    faded = r["health"] in (simple.GONE, simple.FLIPPED)
    steam = {simple.BUILDING: "up", simple.SLOWING: "ask"}.get(r["health"], "down")
    items = [("Is the signal recent?", "Yes" if fresh else "No", f"It came {ago(r['age'])}, on {r['since']:%d %B %Y}." + ("" if fresh else " You'd be joining late."), "up" if fresh else "ask"),
             ("Is it still moving?", r["health"], f"{r['pace']:+.1f}% a month over the last three months, and {r['usual']:+.1f}% a month over the year."
              + (f" The year has been against this trade since {gone_on(r)}." if faded and r["gone"] is not None else ""), steam)]
    items.append(("Is it wilder than usual?", "Yes" if r["wild"] >= stage.WILD else "No", f"The last month has been {r['wild']:.1f} times as volatile as the last year. {stage.WILD:g} or more is a warning.",
                  "ask" if r["wild"] >= stage.WILD else ""))
    if shape:
        big = f"{shape['days']} big day{'' if shape['days'] == 1 else 's'}"
        items.append(("Steady or jumpy?", shape["word"], "None of the last year's move came from big jumps." if not shape["days"] else f"Its {big} went against the move overall." if shape["share"] < 0
                      else f"All of the last year's move, and more, came on {big}." if shape["share"] > 1 else f"About {shape['share']:.0%} of the last year's move came on {big}.", "ask" if shape["word"] == stage.JUMPY else ""))
    if news:
        items.append(news_words(news))
    if company:
        h = health.check(live.signal_log())
        items.append(("Is the rule working lately?", h["state"], HEALTH[h["state"]], {health.STRUGGLING: "down", health.WATCH: "ask"}.get(h["state"], "")))
    if backed:
        items.append(("Do analysts agree?", backed, analysts.explain(forecast), {analysts.BACKED: "up", analysts.NOT: "down"}.get(backed, "")))
    ui.checks(items)


def past_signals(signals: list[dict], year_ago: pd.Timestamp, secret: bool):
    """What the rule said before, and how each one went."""
    ten = signals[-1]["since"] - pd.DateOffset(years=10) if signals else None
    shown = [x for x in signals if (x["since"] >= year_ago or x["until"] is None if secret else x["since"] >= ten)]
    if not shown:
        return
    ui.section("Past signals", "The last year" if secret else "Up to ten years, newest first. The result is the price move in the rule's favour, before costs")
    nb = lambda x: x.replace(" ", "\u00a0")                              # keeps a date on one line
    when = lambda x: nb(f"Pre {x['since']:%b %y}" if x["vague"] else f"{x['since']:%d %b %y}")
    ui.table([{"Rule said": ("BUY" if x["side"] > 0 else "SELL", x["side"]), "From": when(x), "Until": nb(f"{x['until']:%d %b %y}") if x["until"] is not None else "Now"}
              | ({} if secret else {"Result": (f"{x['made']:+.1f}%", x["made"]) if x["made"] is not None else "–"}) for x in reversed(shown[-MOST_PAST:])], left=("From", "Until"), tones=("Rule said", "Result"))
    if secret:
        ui.source("How commodity signals turned out since 2015 isn't shown here. Across all of them, the rule lost money in its final test.")
        return
    over = [x for x in shown if x["until"] is not None and x["made"] is not None]
    if over:
        won = sum(x["made"] > 0 for x in over)
        ui.source(f"{won} of the {len(over)} finished ones made money, and the middle result was {pd.Series([x['made'] for x in over]).median():+.1f}%. A handful of signals on one market is mostly luck, so don't lean on this much."
                  if len(over) > 1 else "There's only one finished signal, which isn't enough to tell you anything.")


def your_move(name: str, ticker: str, account: dict, r: dict, market: paper.Market, reading: dict, outside: bool):
    full = outside and len(account.get("extra") or {}) >= paper.MOST_ADDED
    if full:
        ui.read(f"You've traded {paper.MOST_ADDED} companies outside the usual list, which is the most one simulation takes. You can look, but not trade.")
        return
    state, t = ("New" if reading["side"] else "No signal", None) if outside else paper.standing(name, reading, account, r)
    way = "Buy" if reading["side"] > 0 else "Sell"
    if t is not None and t["path"] is not None:
        ui.read({"Out": "You were in this one with the rule, and got out."}.get(state, "You're in this with the rule. It closes by itself if the rule changes its mind."))
        figures(t)
        if state != "Out" and reading["health"] in (simple.GONE, simple.FLIPPED):
            ui.read(f"The momentum behind this has gone. Would you still {way.lower()} it today? If not, that's a case for getting out. It's your call, because some moves do come back.")
    elif state in ("Skipped", "Order in"):
        ui.read("You skipped this one." if state == "Skipped" else f"Your order to {way.lower()} is in, and goes through at the next price.")
    if state in ("New", "Own only", "Your call", "Skipped", "Out"):
        normal = normal_size(account, market)
        times = pick_size(normal, f"paper_size_{ticker}")
        pounds, worth = times * normal, times * paper.normal_month_worth(account)
        ui.source(f"It'd be about {money(pounds)}, so a normal month would make or lose you {money(worth)}, and the two fees are {2 * account['fee'] / pounds:.1%} of it."
                  + (" That's more than your whole pot, which in real life means trading with borrowed money." if pounds > account["pot"] else "")
                  + (" Selling means you make money if it falls. You don't need to own it first." if reading["side"] < 0 else ""))
    a = b = st.container(horizontal=True)
    if state in ("New", "Own only", "Your call", "Skipped", "Out"):
        label = {"Out": "Get back in", "Skipped": f"{way} it after all"}.get(state, f"{way} with the rule")
        if a.button(label, type="primary", key="paper_take"):
            order(name, reading["side"], True, ticker if state in ("New", "Own only") else "", times)
        if state == "Your call" and b.button("Skip it", key="paper_skip"):
            order(name, reading["side"], False)
    elif state == "Getting out":
        ui.read("Your order to get out goes through at the next price.")
    elif state != "No signal":
        leave(t, state, a, b, "paper")
    if len(market.daily) >= paper.SIZE_DAYS:
        ui.source("Orders go through at the first price after you press. If the market's shut, that's when it next opens." + hours(ticker)
                  + (" The rule's account takes this with you at the same price, always at normal size." if state in ("New", "Own only") else ""))
    own_view(name, account, market, paper.own_idea(name, r), "" if name in paper.tickers(account) else ticker)


def normal_size(account: dict, market: paper.Market) -> float:
    """Pounds in a normal size trade."""
    return paper.normal_month_worth(account) / float(simple.normal_month(market.daily)[-1])


def pick_size(normal: float, key: str) -> float:
    """How big to go on this one trade. It starts on normal every time."""
    names = list(paper.SIZES)
    return paper.SIZES[st.segmented_control("How big?", names, default="Normal", key=key, format_func=lambda n: f"{'½' if n == 'Half' else f'{paper.SIZES[n]:g}'}× £{paper.SIZES[n] * normal:,.0f}") or "Normal"]


def sized(t: dict) -> str:
    return "" if t.get("size", 1) == 1 else next(f", {n.lower()} size" for n, x in paper.SIZES.items() if x == t["size"])


def figures(t: dict):
    ui.strip([("Made", gain(t["profit"])[0], "after costs", ui.tone(round(t["profit"], 2))), ("Costs", money(t["costs"]), "so far"),
              ("Size", money(t["pounds"]), ("bought" if t["side"] > 0 else "sold") + sized(t)), ("Got in", f"{t['in'][0].tz_convert('Europe/London'):%d %b, %H:%M}", f"at {t['in'][1]:,.2f}")])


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

def own_view(name: str, account: dict, market: paper.Market, t: dict | None, ticker: str = ""):
    if t is not None:
        ui.section("Your own view", "Your idea, not the rule's. Scored on its own")
        state = paper.state(t)
        words = ("BUY", "SELL") if state == "Order in" else ("BOUGHT", "SOLD")
        ui.result(words[0 if t["side"] > 0 else 1], t["why"], "up" if t["side"] > 0 else "down")
        if t["path"] is not None:
            figures(t)
        a = b = st.container(horizontal=True)
        if state == "Getting out":
            ui.read("Your order to get out goes through at the next price.")
        else:
            leave(t, state, a, b, "own")
        ui.source("The rule won't close this one, so getting out is up to you" + (", unless it hits your take profit." if account["target"] else "."))
        return
    if len(market.daily) < paper.SIZE_DAYS:
        ui.read(f"You can look, but not trade it yet. Sizing a trade takes about three months of prices, so it opens up around {market.ready(paper.SIZE_DAYS):%d %B %Y}.")
        return
    size = normal_size(account, market)
    worst = float(market.daily.pct_change().tail(simple.LOOKBACK).abs().max())
    with st.expander("Trade your own view instead"):
        ui.source("Buy or sell whatever the rule says. It's scored on its own, and the rule won't close it.")
        with st.form(f"own_{name}", border=False):
            side = st.radio("Which way?", ["Buy", "Sell"], horizontal=True, key=f"own_side_{name}")
            times = pick_size(size, f"own_size_{name}")
            why = st.text_input("Why?", max_chars=280, placeholder="What do you know, and why isn't it in the price yet?", key=f"own_why_{name}")
            if st.form_submit_button("Trade my view"):
                if len(why.split()) < 3:
                    st.warning("Write why first. A few words is enough.")
                else:
                    order(name, 1.0 if side == "Buy" else -1.0, True, ticker, times, own=True, why=" ".join(why.split()))
        ui.source(f"Its biggest move in a day over the last year was {worst:.0%}, and a move like that would be worth {money(size * worst)} at normal size."
                  + (" It's new, so expect bigger surprises than its short past suggests." if market.new else ""))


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
    ui.table([{"Ended": f"{pd.Timestamp(p['ended']):%d %b %Y}", "Signal": f"{p['line']:.2f}", "Steam": f"{p['cut']:.0%}", "You": grew(p, "you"), "The rule": grew(p, "rule"), "Sharpe": f"{p['sharpe']['you']:.2f}" if (p.get("sharpe") or {}).get("you") is not None else "–",
               "Days": str((pd.Timestamp(p["ended"]) - pd.Timestamp(p["opened"])).days), "Own ideas": gain(p.get("own", 0.0)), "Trades": str(p["trades"]), "Pot": f"£{p['pot']:,}", "Size": f"{p['risk']:.2%}",
               "Take profit": months(p["target"])} for p in reversed(old)], tones=("You", "The rule", "Own ideas"), hide=("Sharpe", "Days", "Own ideas", "Trades", "Pot", "Size", "Take profit"))
    ui.source("The more settings you try, the more likely one looks good by luck.")
