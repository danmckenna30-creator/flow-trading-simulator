from html import escape

import numpy as np
import pandas as pd
import streamlit as st

from terminal import flow, live, ui
from terminal.flow import AVELLANEDA_STOIKOV, BEST, DESK_LEAN, HEDGE_WITH, INDEX, MATCH, MODELS, NAMES, SAME, Book, Params

S = st.session_state
VIEWS = {"Yields up": -1.0, "Slightly up": -0.5, "No view": 0.0, "Slightly down": 0.5, "Yields down": 1.0}


def new_order():
    S["order"] = flow.random_order(S["book"].rng)
    S["order_no"] = S.get("order_no", 0) + 1


def new_session():
    old = S.get("book")
    S["book"] = Book(live.flow_market(), old.params if old else Params(), seed=int(np.random.default_rng().integers(1e9)))
    S["flow_message"] = None
    new_order()


if "book" not in S:
    new_session()
book: Book = S["book"]
p: Params = book.params


# ── Actions ────────────────────────────────────────────────────────────────

def send_price(size, quote):
    order = S["order"]
    out = book.show_quote(order, size, quote)
    if not out["won"]:
        S["flow_message"] = ("Lost.", f"{order.client} dealt with another bank. You were number {out['rank']} of "
                                      f"{p.rivals + 1}, {out['gap']:.2f}bp behind the best price.", "down")
    else:
        text = (f"{order.client} dealt with you. You charged {ui.money(out['spread'])}. The next best price was "
                f"{out['gap']:.2f}bp behind yours.")
        if abs(out["curse"]) >= 1:
            text += f" Your mid was off by {abs(out['curse'] / out['spread'] * quote) if out['spread'] else 0:.2f}bp, which " \
                    f"{'cost' if out['curse'] < 0 else 'made'} you {ui.money(abs(out['curse']))}."
        if out["informed"]:
            text += f" Then yields moved the client's way, which cost you {ui.money(-out['informed'])}."
        S["flow_message"] = ("Won.", text, "up")
    new_order()


def pass_order():
    book.decline(S["order"])
    S["flow_message"] = ("Passed.", "Yields kept moving while you waited for the next client.", "")
    new_order()


def do_hedge(instrument, ratio, fraction):
    done = book.hedge(instrument, ratio, fraction)
    if done:
        S["flow_message"] = ("Hedged.", f"It cost {ui.money(done['cost'])}. A normal day on the book is now "
                                        f"{ui.money(book.swing())}.", "")


def end_day():
    made = book.end_day()
    S["flow_message"] = (f"Day {book.day}.", f"Yields moved overnight and the book {'made' if made >= 0 else 'lost'} "
                                             f"{ui.money(abs(made))}.", "up" if made >= 0 else "down")


# ── Page ───────────────────────────────────────────────────────────────────

clock = 8 * 60 + int(book.minutes)
ui.page("Flow simulator", f"Day {book.day}, {clock // 60 % 24:02d}:{clock % 60:02d}")
if not book.log:
    ui.read(f"You make prices in gilts and SONIA swaps. Each client asks you and {p.rivals} other "
            f"dealer{'s' if p.rivals > 1 else ''}, and the best price gets the trade. You keep the risk until you hedge it "
            "or another client takes it away.")
else:
    wins = sum(r["result"] == "Won" for r in book.log)
    standing = "flat" if abs(book.total) < 0.5 else f"{'up' if book.total > 0 else 'down'} {ui.money(abs(book.total))}"
    ui.read(f"You are {standing} after winning {wins} of {len(book.log)} "
            f"requests. On a normal day the book would make or lose {ui.money(book.swing())}.")

ticket, risk = st.columns([11, 9], gap="large")
order = S["order"]
with ticket:
    ui.section("Client request")
    if S.get("flow_message"):
        ui.result(*S["flow_message"])
    ui.html(f"<table class='t'><tbody><tr><td class='l quiet' style='width:7rem'>Client</td><td class='l'>{escape(order.client)}"
            f"</td></tr><tr><td class='l quiet'>Trade</td><td class='l' style='font-size:1.15rem;font-weight:600'>"
            f"{escape(order.describe())}</td></tr>"
            f"<tr><td class='l quiet'>Reason given</td><td class='l'>{escape(order.reason)}</td></tr></tbody></table>")
    a, b = st.columns(2, gap="medium")
    step = 5.0 if order.size_m >= 20 else 1.0
    size = a.slider("Size you quote for (£m)", step, max(order.size_m * 1.5 // step * step, 2 * step), order.size_m, step,
                    format="%.0f", key=f"size_{S['order_no']}")
    view = VIEWS[S.get("view_pick", "No view")] if p.max_view_bp > 0 else 0.0
    model = book.quote(order, size, view)
    suggestion = round(float(model.total), 2)
    top = float(np.ceil(max(2.5 * model.typical, suggestion * 1.5) * 10) / 10)
    quote = b.slider("Your quote (bp from mid)", 0.0, top, suggestion, 0.01,
                     key=f"quote_{S['order_no']}_{size}_{suggestion}")

    # A dealer buys at the higher yield, which is the lower price.
    mid, other = book.level[order.index], float(book.quote(order, size, view, side=-order.side).total)
    buy, sell = (quote, other) if order.side > 0 else (other, quote)
    words = ("You receive at", "You pay at") if order.instrument.endswith("swap") else ("You buy at", "You sell at")
    ui.html(f"<div class='two'><div class='{'live' if order.side > 0 else ''}'>{words[0]}<div class='p'>{(mid + buy) / 100:.4f}%</div></div>"
            f"<div class='{'live' if order.side < 0 else ''}'>{words[1]}<div class='p'>{(mid - sell) / 100:.4f}%</div></div></div>")
    parts = [f"{model.margin:.2f} for the trade", f"{model.curse:.2f} for the winner's curse"]
    parts += [f"{model.client:.2f} because funds are sometimes right"] if model.client > 0 else []
    parts += [f"{model.lean:+.2f} for the risk you hold"] if abs(model.lean) >= 0.005 else []
    parts += [f"{model.view:+.2f} for your view"] if abs(model.view) >= 0.005 else []
    ui.source(f"{p.model} suggests {suggestion:.2f}bp: {', '.join(parts)}. An average dealer charges "
              f"{model.typical + model.client:.2f}bp.")

    dv01, after = book.dv01(order, size), book.position_after(order, size)
    win = float(flow.win_probability(quote - model.client, model.typical, book.error_sd(order.index), p))
    alone = np.zeros(len(NAMES))
    alone[order.index] = dv01
    cover = flow.hedge_trades(book.market.cov, alone, "Long gilt future", BEST)[flow.FUTURE]
    cost = abs(cover) * float(flow.hedge_cost_bp(book.market, flow.FUTURE, cover, p))
    ui.strip([("Chance you win", f"{win:.0%}", f"Against {p.rivals} other{'s' if p.rivals > 1 else ''}"),
              ("You charge", ui.money(dv01 * quote), f"{ui.money(dv01)} per bp"),
              ("Hedging it costs", ui.money(cost), "About, in futures"),
              ("Normal day", ui.short(book.swing(after)), f"{ui.short(book.swing())} now")])
    allowed = book.within_limits(after)
    if not allowed:
        st.warning("That trade would take you past your risk limits. Cut the size, or hedge first.")
    a, b = st.columns(2)
    a.button("Send this price", type="primary", width="stretch", disabled=not allowed, on_click=send_price, args=(size, quote))
    b.button("Pass", width="stretch", on_click=pass_order)

with risk:
    ui.section("Your risk", "What you make if that yield falls by 1bp. Blue gains when yields fall, orange when they rise.")
    up, steeper = book.scenarios()
    ui.ladder(NAMES, book.position, [
        ("Net", f"{book.net:+,.0f}" if abs(book.net) >= 1 else "0"),
        ("Normal day, up or down", ui.money(book.swing())),
        ("If all yields rise 10bp", ui.money(up)),
        ("If the curve steepens 10bp", ui.money(steeper))])
    if np.abs(book.position).max() >= 1:
        a, b = st.columns(2)
        instrument = a.selectbox("Hedge with", HEDGE_WITH, key="hedge_with")
        ratio = b.selectbox("Sized to", [BEST, MATCH], key="hedge_ratio", disabled=instrument == SAME)
        plan = book.plan_hedge(instrument, ratio)
        if instrument != SAME and plan["trades"].any():
            t = plan["trades"][INDEX[instrument]]
            millions = abs(t) / book.market.dv01[INDEX[instrument]]
            verb = ("Receive fixed on" if t > 0 else "Pay fixed on") if instrument.endswith("swap") else "Buy" if t > 0 else "Sell"
            what = f"{verb} £{millions:.1f}m of the {instrument.lower()}" + (
                f", {millions / flow.CONTRACT_M:.0f} contracts" if instrument == "Long gilt future" else "")
        else:
            what = "Trade out of everything" if plan["trades"].any() else ""
        ui.source(f"{what}. It costs about {ui.money(plan['cost'])}. A normal day goes from {ui.money(book.swing())} to "
                  f"{ui.money(plan['swing'])}." if what else "This hedge has nothing left to take off.")
        a, b = st.columns(2)
        a.button("Hedge half", width="stretch", on_click=do_hedge, args=(instrument, ratio, 0.5), disabled=not what)
        b.button("Hedge all", width="stretch", on_click=do_hedge, args=(instrument, ratio, 1.0), disabled=not what)
    a, b = st.columns(2)
    a.button("End the day", width="stretch", on_click=end_day, help="Keep the book overnight and take whatever happens.")
    b.button("Start again", width="stretch", on_click=new_session)

ui.section("P&L by source")
ui.strip([("Total", ui.money(book.total), "", ui.tone(round(book.total))),
          ("Charged", ui.money(book.pnl["spread"]), "On trades you won"),
          ("Winner's curse", ui.money(book.pnl["curse"]), "Your mid was wrong"),
          ("Informed clients", ui.money(book.pnl["informed"]), "Moved after they dealt"),
          ("Level of yields", ui.money(book.pnl["level"]), "The whole curve moved"),
          ("Curve and basis", ui.money(book.pnl["curve"]), "What hedges miss"),
          ("Hedging", ui.money(book.pnl["hedge"]), "Cost of trading out")])
if len(book.history) > 2:
    fig = ui.lines(pd.DataFrame({"Total": book.history}), fmt=",.0f")
    fig.update_yaxes(tickformat=",.0f", title="Total, £")
    fig.update_xaxes(title="Clients, hedges and overnights so far", dtick=1 if len(book.history) < 12 else None)
    fig.add_hline(y=0, line=dict(color=ui.RULE, width=1))
    ui.chart(fig, 220, legend=False, key="flow_pnl")

if book.log:
    with st.expander(f"Trade log ({len(book.log)})"):
        log = pd.DataFrame(book.log)[::-1]
        st.dataframe(log, hide_index=True, width="stretch", column_config={
            "day": "Day", "minute": "Minute", "result": "Result", "client": "Client", "trade": "Trade",
            "size_m": st.column_config.NumberColumn("£m", format="%.0f"),
            "quote_bp": st.column_config.NumberColumn("Quote bp", format="%.2f"),
            "rank": st.column_config.NumberColumn("Rank", format="%d", help="1 means yours was the best price."),
            "gap_bp": st.column_config.NumberColumn("Gap bp", format="%.2f", help="To the next best price, or to the winner."),
            "charged": st.column_config.NumberColumn("Charged £", format="%d"),
            "mid_error": st.column_config.NumberColumn("Mid error £", format="%d"),
            "moved_after": st.column_config.NumberColumn("Moved after £", format="%d")})
        st.download_button("Download the log", log.to_csv(index=False), "flow_log.csv", "text/csv")

with st.expander("Settings"):
    ui.source("Changes apply from the next quote, and to the flow lab. Your position and P&L stay as they are.")
    a, b, c = st.columns(3, gap="large")
    with a:
        p.model = st.selectbox("Quoting model", MODELS, MODELS.index(p.model))
        if p.model == DESK_LEAN:
            p.max_lean_bp = st.slider("Max inventory lean (bp)", 0.0, 1.5, p.max_lean_bp, 0.05,
                                      help="How far the quote leans when your net limit is full.")
        if p.model == AVELLANEDA_STOIKOV:
            p.risk_aversion = st.slider("Risk aversion γ (millionths)", 0.1, 10.0, p.risk_aversion, 0.1)
            p.horizon_min = st.slider("Holding time (minutes)", 5.0, 510.0, p.horizon_min, 5.0,
                                      help="How long you expect to be stuck with a position.")
        st.select_slider("Your view on yields", list(VIEWS), "No view", key="view_pick")
        p.max_view_bp = st.slider("Max view skew (bp)", 0.0, 1.0, p.max_view_bp, 0.05)
    with b:
        p.rivals = st.slider("Other dealers asked", 1, 7, p.rivals)
        p.rival_spread = st.slider("How much their quotes vary", 0.1, 0.8, p.rival_spread, 0.05,
                                   help="As a share of an average quote.")
        p.mid_error = st.slider("How wrong a dealer's mid can be", 0.0, 1.0, p.mid_error, 0.05,
                                help="As a share of the market spread. This is what creates the winner's curse.")
        p.informed_right = st.slider("Chance a fund is right", 0.0, 1.0, p.informed_right, 0.05,
                                     help="How often yields move a fund's way straight after it trades.")
        p.informed_move_bp = st.slider("How far yields then move (bp)", 0.0, 5.0, p.informed_move_bp, 0.25)
    with c:
        p.vol_multiplier = st.slider("Volatility multiplier", 0.5, 3.0, p.vol_multiplier, 0.1)
        p.impact_factor = st.slider("Market impact factor", 0.0, 1.5, p.impact_factor, 0.05)
        p.slippage = st.slider("Slippage (× market spread)", 0.0, 2.0, p.slippage, 0.05)
        p.hedge_delay_s = st.slider("Hedge delay (seconds)", 0.0, 120.0, p.hedge_delay_s, 5.0,
                                    help="Yields can move either way before your hedge is done.")

with st.expander("How this works"):
    st.markdown("""
**DV01** is what a position makes or loses when its yield moves 1bp. £10m of 10-year gilts is about £7,700 per bp. It lets you
add up a 2-year and a 30-year, which £m does not.

**Winning the trade.** Every dealer quotes a distance from where it thinks mid is, and nobody knows mid exactly. The dealer whose
mid is most wrong in the client's favour tends to win. That is the winner's curse, and it gets worse as more dealers are asked.

**Avellaneda-Stoikov (2008)** moves your mid against what you hold, then adds a margin:
""")
    st.latex(r"r_i = s_i - \gamma\,(T-t)\,(\Sigma q)_i \qquad \text{margin} = \frac{1}{\gamma}\ln\!\left(1 + \frac{\gamma}{k}\right)")
    st.markdown("""
Here q is your DV01 at every point on the curve and Σ is how yields move together. The original paper has one asset. Using Σ means
that if you are long 30-year gilts, you also pay less for 10-years. k is how fast you lose trades as you widen, and it comes from
the auction: more dealers, higher k, thinner margin.

**What is real.** Starting yields, volatilities and correlations come from the Bank of England's gilt and SONIA swap curves over the
last 250 days. Its swap curve stops at 25 years.

**What is not.** Spreads, volumes, client sizes and rival dealers are round illustrative numbers. The future is modelled as the
10-year gilt plus a small assumed wobble. Convexity, carry and funding are left out, and volatility is constant.
""")
ui.source(f"Yields from the Bank of England, {book.market.date:%d %B %Y}. Simulated from there.")
