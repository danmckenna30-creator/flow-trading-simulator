from html import escape

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from terminal import flow, ui
from terminal.flow import ASSETS, AVELLANEDA_STOIKOV, DESK_SKEW, HEDGE_TRIGGER, MAX_POSITION, MODELS, Book, Params

S = st.session_state
VIEWS = {"Bearish": -1.0, "Slightly bearish": -0.5, "Neutral": 0.0, "Slightly bullish": 0.5, "Bullish": 1.0}


def new_order():
    S["order"] = flow.random_order(S["book"].rng, S.get("desk", "All"), S.get("region", "Global"))
    S["order_no"] = S.get("order_no", 0) + 1


def new_session():
    S["book"] = Book(S["book"].params if "book" in S else Params(), seed=int(np.random.default_rng().integers(1e9)))
    S["flow_message"] = None
    S.pop("coach", None)
    new_order()


if "book" not in S:
    new_session()
book: Book = S["book"]
p: Params = book.params


# ── Actions ────────────────────────────────────────────────────────────────

def show_quote(size, quote):
    order = S["order"]
    out = book.show_quote(order, size, quote)
    if not out["dealt"]:
        S["flow_message"] = ("info", f"{order.client} dealt elsewhere. At {quote:.2f}bp you had a {out['win_chance']:.0%} chance.")
    elif out["adverse"]:
        S["flow_message"] = ("warning", f"Dealt, and you earned {ui.money(out['spread'])}. Then the price moved against you: "
                                        f"this client knew something. It cost {ui.money(-out['adverse'])}.")
    else:
        S["flow_message"] = ("success", f"Dealt. You earned {ui.money(out['spread'])} of spread and now hold the risk.")
    new_order()


def pass_order():
    book.decline(S["order"])
    S["flow_message"] = ("info", "You passed. The market kept moving while you waited for the next client.")
    new_order()


def hedge(names, fraction):
    done = [h for n in names if (h := book.hedge(n, fraction))]
    cost = sum(h["cost"] for h in done)
    S["flow_message"] = ("info", f"Hedged ${sum(h['size_m'] for h in done):.1f}m for {ui.money(cost)}.")


def end_day():
    gap = book.end_day()
    S["flow_message"] = ("success" if gap >= 0 else "warning",
                         f"Day {book.day} begins. Prices gapped overnight and your book made {ui.money(gap)}."
                         if gap >= 0 else f"Day {book.day} begins. Prices gapped overnight and your book lost {ui.money(-gap)}.")


# ── Page ───────────────────────────────────────────────────────────────────

st.title("Flow simulator")
held = book.positions()
gross = sum(abs(v) for v in held.values())
if not book.log:
    ui.read("You are the market maker. Clients ask for a price, you quote one, and if they deal you own the risk. "
            "Earn the spread without letting the position hurt you.")
else:
    ui.read(f"You are {'up' if book.total >= 0 else 'down'} <b>{ui.money(abs(book.total))}</b> after "
            f"<b>${book.traded_m:.1f}m</b> of client trades, holding <b>${gross:.1f}m</b> of risk.")

ticket, book_col = st.columns([3, 2], gap="large")
with ticket:
    st.header("Client on the line")
    if S.get("flow_message"):
        getattr(st, S["flow_message"][0])(S["flow_message"][1].replace("$", "\\$"))
    order, asset = S["order"], ASSETS[S["order"].asset]
    st.markdown(
        f"<div class='ticket'><div class='small'>{escape(order.client)}</div>"
        f"<div class='big'>{'Buys' if order.client_buys else 'Sells'} ${order.size_m:.2f}m {escape(order.asset)}</div>"
        f"<div class='small'>{escape(order.reason)}. If they deal you will be "
        f"{'selling to' if order.client_buys else 'buying from'} them.</div></div>", unsafe_allow_html=True)

    size = st.slider("Size ($m)", 0.25, max(order.size_m * 1.5, 0.5), order.size_m, 0.25, key=f"size_{S['order_no']}",
                     help="You can offer to deal in less than they asked for, or more.")
    view = 0.0
    if p.view_weight > 0:
        view = VIEWS[st.select_slider("Your view on this market", list(VIEWS), "Neutral", key=f"view_{order.asset}")]
    model = book.quote(order, size, view)
    suggestion = round(float(model.quote_bps), 2)
    top = float(np.ceil(max(4 * model.reference_bps, suggestion * 1.2)))
    quote = st.slider("Your quote (bp from mid)", 0.0, top, suggestion, 0.05,
                      key=f"quote_{S['order_no']}_{size}_{view}_{p.model}")

    parts = [f"{model.base_bps:.2f} for the trade"]
    if abs(model.inventory_bps) > 0.005:
        parts.append(f"{model.inventory_bps:+.2f} for the position you already hold")
    if abs(model.view_bps) > 0.005:
        parts.append(f"{model.view_bps:+.2f} for your view")
    st.caption(f"{p.model} suggests {suggestion:.2f}bp: " + ", ".join(parts)
               + f". A typical dealer would show {model.reference_bps:.2f}bp.")

    win = float(flow.win_probability(quote, model.reference_bps, p))
    earned = size * flow.USD_PER_BP_LOT * quote
    cost = size * flow.USD_PER_BP_LOT * float(flow.expected_hedge_cost(asset, size, p))
    after = book.position_after(order, size)
    ui.strip([("Chance they deal", f"{win:.0%}"),
              ("You earn", ui.money(earned), "If they deal"),
              ("Cost to hedge", ui.money(cost), "If you trade straight out"),
              ("Position after", f"{'-' if after < 0 else ''}${abs(after):.2f}m",
               "Short" if after < -0.01 else "Long" if after > 0.01 else "Flat",
               "warn" if abs(after) >= HEDGE_TRIGGER else "")])
    allowed = book.within_limit(order, size)
    if not allowed:
        st.warning(f"That would take you past the \\${MAX_POSITION:.0f}m limit. Cut the size or hedge first.")
    a, b = st.columns(2)
    a.button("Show this quote", type="primary", width="stretch", disabled=not allowed, on_click=show_quote, args=(size, quote))
    b.button("Pass", width="stretch", on_click=pass_order)

with book_col:
    st.header("Your book")
    if held:
        rows = pd.DataFrame({
            "Market": [k.split(" (")[0] for k in held], "$m": list(held.values()),
            "Normal day": [abs(v) * 1e6 * ASSETS[k].daily_vol_bps * p.vol_multiplier / 1e4 for k, v in held.items()]})
        rows = rows.sort_values("Normal day", ascending=False)
        st.dataframe(rows.style.format({"Normal day": ui.money}), hide_index=True, width="stretch", column_config={
            "$m": st.column_config.NumberColumn(format="%+.2f"),
            "Normal day": st.column_config.NumberColumn(
                help="What a typical one-day move would make or lose you.")})
        target = st.selectbox("Hedge", ["Everything", *held], key="hedge_target")
        names = list(held) if target == "Everything" else [target]
        a, b = st.columns(2)
        a.button("Hedge half", width="stretch", on_click=hedge, args=(names, 0.5))
        b.button("Hedge all of it", width="stretch", on_click=hedge, args=(names, 1.0))
        big = [n.split(" (")[0] for n, v in held.items() if abs(v) >= HEDGE_TRIGGER]
        if big:
            st.caption(f"Over the \\${HEDGE_TRIGGER:.0f}m hedge trigger: {', '.join(big)}. Hedging costs money for certain. "
                       "Waiting risks a bad move, but the next client may take you out for free.")
    else:
        st.info("You are flat. Quote a client to build a position.")
    clock = 8 * 60 + int(book.minutes)
    st.caption(f"Day {book.day}, {clock // 60 % 24:02d}:{clock % 60:02d}. Prices move every time a client calls.")
    a, b = st.columns(2)
    a.button("End the day", width="stretch", on_click=end_day, help="Carry your book overnight and take the gap.")
    b.button("Start again", width="stretch", on_click=new_session)

st.header("Where the money came from")
ui.strip([("Total", ui.money(book.total), "", ui.tone(round(book.total))),
          ("Spread", ui.money(book.pnl["spread"]), "Paid by clients"),
          ("Informed clients", ui.money(book.pnl["adverse"]), "Price jumped after they dealt"),
          ("Price moves", ui.money(book.pnl["inventory"]), "On what you were holding"),
          ("Hedging", ui.money(book.pnl["hedge"]), "Spread, slippage and impact"),
          ("Overnight", ui.money(book.pnl["overnight"]), "Gaps between days")])
if len(book.history) > 2:
    fig = ui.lines(pd.DataFrame({"Total": book.history}), fmt=",.0f")
    fig.update_yaxes(tickformat="$,.0f")
    fig.update_xaxes(title=dict(text="Clients, hedges and overnights so far", font=dict(size=13)))
    fig.add_hline(y=0, line=dict(color="#5A708C", width=1))
    ui.chart(fig, 240, legend=False, key="flow_pnl")

with st.expander("Settings"):
    st.caption("Changes apply from the next quote. Your position and P&L stay as they are.")
    a, b, c = st.columns(3, gap="large")
    with a:
        st.markdown("**How you quote**")
        p.model = st.selectbox("Quoting model", MODELS, MODELS.index(p.model))
        if p.model == DESK_SKEW:
            p.max_lean_bps = st.slider("Max inventory lean (bp)", 0.0, 20.0, p.max_lean_bps, 0.5,
                                       help="How far the quote leans when your position limit is full.")
        if p.model == AVELLANEDA_STOIKOV:
            p.risk_aversion = st.slider("Risk aversion γ (×0.0001)", 0.1, 10.0, p.risk_aversion, 0.1)
            p.horizon_min = st.slider("Holding horizon (minutes)", 5.0, 390.0, p.horizon_min, 5.0,
                                      help="How long you expect to be stuck with a position.")
        p.view_weight = st.slider("View weight", 0.0, 1.0, p.view_weight, 0.05,
                                  help="0 leans only on your position. 1 leans only on your view.")
        p.max_view_skew_bps = st.slider("Max view skew (bp)", 0.0, 20.0, p.max_view_skew_bps, 0.5)
    with b:
        st.markdown("**Clients**")
        S["desk"] = st.selectbox("Desk", ["All", "FX", "Rates", "Equities", "Commodities"], key="desk_pick")
        S["region"] = st.selectbox("Region", ["Global", "US", "Europe", "Asia"], key="region_pick")
        p.quote_sensitivity = st.slider("Quote sensitivity k", 0.5, 3.0, p.quote_sensitivity, 0.1,
                                        help="How quickly clients walk away as you widen.")
        p.toxic_flow_prob = st.slider("Toxic flow probability", 0.0, 1.0, p.toxic_flow_prob, 0.05,
                                      help="How often an informed client turns out to be right.")
        p.toxic_jump_bps = st.slider("Toxic jump (bp)", 0.0, 50.0, p.toxic_jump_bps, 1.0,
                                     help="For a market that moves 1% a day. Scaled up or down for the others.")
    with c:
        st.markdown("**Market**")
        p.vol_multiplier = st.slider("Vol multiplier", 0.5, 3.0, p.vol_multiplier, 0.1)
        p.overnight_vol_scale = st.slider("Overnight vol scale", 0.0, 3.0, p.overnight_vol_scale, 0.1,
                                          help="Overnight gap size, as a multiple of a normal day.")
        p.slippage_min, p.slippage_max = st.slider("Slippage (× market spread)", 0.0, 8.0, (p.slippage_min, p.slippage_max), 0.5)
        p.latency_ms_max = st.slider("Max latency (ms)", 0.0, 5000.0, p.latency_ms_max, 100.0)
        p.impact_factor = st.slider("Market impact factor", 0.0, 1.5, p.impact_factor, 0.05)

# ── Test the models ────────────────────────────────────────────────────────

st.header("Which way of quoting is best?")
st.markdown("Run each model through the same 1,000 simulated days, with the same clients, prices and luck. "
            "Any difference comes from how it quotes.")
a, b = st.columns([2, 1], vertical_alignment="bottom")
market = a.selectbox("Market", list(ASSETS), index=list(ASSETS).index("Brent crude (BZ=F)"), key="test_market")
if b.button("Run the test", width="stretch"):
    S["test"] = (market, flow.compare_models(market, p, sessions=1000))
if "test" in S:
    tested, results = S["test"]
    fig = go.Figure()
    for (name, r), colour in zip(results.items(), (ui.BLUE, ui.TEAL, ui.ORANGE)):
        fig.add_scatter(x=[r["p5"], r["p95"]], y=[name, name], mode="lines", line=dict(color=colour, width=8),
                        opacity=0.45, hoverinfo="skip")
        fig.add_scatter(x=[r["mean"]], y=[name], mode="markers+text", marker=dict(color=colour, size=14),
                        text=[ui.money(r["mean"])], textposition="top center", textfont=dict(color=ui.INK), hoverinfo="skip")
    fig.add_vline(x=0, line=dict(color="#5A708C", width=1))
    fig.update_xaxes(tickformat="$,.0f")
    fig.update_yaxes(range=[len(results) - 0.6, -0.6])
    ui.chart(fig, 250, legend=False, key="test_chart", hover=False, grid=False)
    st.caption(f"{tested}. The dot is the average day. The bar runs from a bad day (1 in 20) to a good day (1 in 20).")
    st.dataframe(pd.DataFrame([{
        "Model": m, "Average P&L": r["mean"], "Risk (std dev)": r["std"], "P&L per unit of risk": r["mean"] / r["std"],
        "Losing days": r["loss_rate"] * 100, "Average position $m": r["avg_position"], "Clients won": r["win_rate"] * 100}
        for m, r in results.items()]).style.format({"Average P&L": ui.money, "Risk (std dev)": ui.money}), hide_index=True, width="stretch", column_config={
            "P&L per unit of risk": st.column_config.NumberColumn(format="%.2f"),
            "Losing days": st.column_config.NumberColumn(format="%.0f%%"),
            "Average position $m": st.column_config.NumberColumn(format="%.1f"),
            "Clients won": st.column_config.NumberColumn(format="%.0f%%")})
    st.caption("This is a simulation with random prices. It shows how the models handle risk. It says nothing about "
               "whether a strategy would make money in real markets.")

# ── Review ─────────────────────────────────────────────────────────────────

if book.log:
    with st.expander(f"Decision log ({len(book.log)})"):
        log = pd.DataFrame(book.log)[::-1]
        st.dataframe(log, hide_index=True, width="stretch", column_config={
            "day": "Day", "minute": "Minute", "action": "Result", "asset": "Market", "client": "Client", "side": "Side",
            "size_m": st.column_config.NumberColumn("Size $m", format="%.2f"),
            "quote_bps": st.column_config.NumberColumn("Quote bp", format="%.2f"),
            "win_chance": st.column_config.NumberColumn("Chance", format="percent"),
            "spread_usd": st.column_config.NumberColumn("Earned", format="$%d"), "note": "What happened next"})
        st.download_button("Download the log", log.to_csv(index=False), "flow_log.csv", "text/csv")
    recent = "\n".join(f"{r['action']}: client {r['side'].lower()}s ${r['size_m']}m {r['asset']} at {r['quote_bps']}bp, "
                       f"{r['client']}. {r['note']}" for r in book.log[-25:])
    ui.commentary("Get feedback on this session", f"""You are a senior market maker reviewing a junior's simulated session.
In under 180 words: what they did well, what cost them, and one habit to change. Refer to specific trades. Be direct and
don't invent anything.
P&L in USD: { {k: round(v) for k, v in book.pnl.items()} }, total {book.total:.0f}. Position now in $m: { {k: round(v, 2) for k, v in held.items()} }.
Hedge trigger ${HEDGE_TRIGGER:.0f}m, limit ${MAX_POSITION:.0f}m.
Decisions, oldest first:
{recent}""", "coach")

with st.expander("How the maths works"):
    st.markdown("""
**Reference quote.** What a typical dealer would show. It covers about 15 seconds of price risk, or the market spread if
that is wider, plus the market impact of the size. Impact follows the square-root law: four times the size costs twice as much per dollar.

**Chance the client deals.** It falls away as you widen, so expected revenue peaks at a quote of 1/k:
""")
    st.latex(r"P(\text{deal}) = e^{-k\,\delta} \qquad \frac{d}{d\delta}\left(\delta\,e^{-k\delta}\right) = 0 \;\Rightarrow\; \delta^* = \frac{1}{k}")
    st.markdown("""
**Desk skew.** A straight-line lean. If you are long, you charge sellers more and buyers less, up to the maximum lean when
your limit is full.

**Avellaneda-Stoikov (2008).** The lean comes from risk instead of a fixed number. First work out the price at which you
are happy to hold what you have, then quote around it:
""")
    st.latex(r"r = s - q\,\gamma\,\sigma^2 (T-t) \qquad \delta^{bid} + \delta^{ask} = \gamma\,\sigma^2 (T-t) + \frac{2}{\gamma}\ln\!\left(1 + \frac{\gamma}{k}\right)")
    st.markdown("""
Here s is the mid price, q your position, γ how much you dislike risk, σ volatility and T−t how long you expect to hold.
The lean grows with volatility squared, so the same position gets a much bigger lean in natural gas than in EUR/USD. That is
why it controls risk better in jumpy markets.

**What this leaves out.** Prices are random with no trend, volatility is constant, and spreads and volumes are round
illustrative numbers. Order books, competitors reacting to you, and correlated hedges are not modelled.
""")
ui.chat(f"Flow simulator. P&L {book.pnl}, total {book.total:.0f}. Positions $m {held}. Model {p.model}. "
        f"Current order: {S['order'].client} {'buys' if S['order'].client_buys else 'sells'} ${S['order'].size_m}m {S['order'].asset}. "
        f"Reference quote {model.reference_bps:.2f}bp, suggested {suggestion:.2f}bp.", "flow", "Ask a trading question")
