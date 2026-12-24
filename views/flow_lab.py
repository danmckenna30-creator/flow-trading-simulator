import pandas as pd
import streamlit as st

from terminal import flow, live, ui
from terminal.flow import BEST, MATCH, NAMES, NET_LIMIT, Params

S = st.session_state
WEEKS = 500
p: Params = S["book"].params if "book" in S else Params()
market = live.flow_market()


def results(points: dict[str, dict], first: str):
    ui.table([{first: name, "Average week": (ui.short(r["mean"]), r["mean"]), "Std dev": ui.short(r["std"]),
               "Average / std dev": f"{r['mean'] / r['std']:+.2f}", "Bad week, 1 in 20": ui.short(r["bad_week"]),
               "Losing weeks": f"{r['loss_rate']:.0%}", "Trades won": f"{r['win_rate']:.0%}",
               "Hedging": ui.short(r["buckets"]["hedge"])} for name, r in points.items()],
             tones=("Average week",), hide=("Average / std dev", "Trades won", "Losing weeks", "Hedging"))
    error = max(r["error"] for r in points.values())
    ui.source(f"{WEEKS} simulated weeks of about {5 * round(flow.TRADING_MINUTES / p.minutes_between_orders)} client requests. "
              f"Averages are good to about ±{ui.short(2 * error)}. Whatever is left on Friday is sold at the usual cost.")


ui.page("Flow lab", f"Yields to {market.date:%d %B %Y}")
ui.read("Run the same simulated weeks under different rules. Every rule sees identical clients, rival prices and yield moves, so "
        "the differences come from the rule.")
question = st.segmented_control("Question", ["When to hedge", "What to hedge with", "How many dealers", "How to quote"],
                                default="When to hedge", label_visibility="collapsed", key="lab_question") or "When to hedge"

if question == "When to hedge":
    a, b, _ = st.columns([2, 2, 3])
    instrument = a.selectbox("Hedge with", flow.HEDGE_WITH)
    ratio = b.selectbox("Sized to", [BEST, MATCH], disabled=instrument == flow.SAME)
    runs = live.experiment("when_to_hedge", p, market, WEEKS, instrument=instrument, ratio=ratio)
    names = {0: "After every trade", NET_LIMIT: "Only at the limit"}
    points = {names.get(t, f"At £{t / 1000:.0f}k"): r for t, r in runs.items()}
    best = max(points, key=lambda n: points[n]["mean"] / points[n]["std"])
    at_once = points["After every trade"]
    ui.section("Waiting to hedge: what you save and what you risk",
               "Hedge once the hedge you need reaches this many £ per bp. Up and to the left is better.")
    ui.risk_and_return(points, joined=True, key="when")
    name = best[0].lower() + best[1:] + (" per bp" if best.startswith("At") else "")
    if best == "After every trade":
        ui.read("With these settings, hedging after every trade gives the best return for the risk.")
    else:
        ui.read(f"Hedging {name} averages {ui.short(points[best]['mean'])} a week, against "
                f"{ui.short(at_once['mean'])} when you hedge every trade. It saves "
                f"{ui.short(points[best]['buckets']['hedge'] - at_once['buckets']['hedge'])} of hedging, because later clients often "
                f"trade the other way. The price is a standard deviation of {ui.short(points[best]['std'])}, up from "
                f"{ui.short(at_once['std'])}.")
    results(points, "Hedge")

elif question == "What to hedge with":
    a, b, _ = st.columns([2, 2, 3])
    name = a.selectbox("You are long", NAMES[:-1], index=3)
    millions = b.number_input("Size (£m)", 1, 500, 10)
    dv01 = millions * float(market.dv01[NAMES.index(name)])
    choices = flow.hedge_choices(market, name, dv01, p)
    before = float(flow.normal_day(market.cov, [dv01 if n == name else 0 for n in NAMES], p.vol_multiplier))
    ui.section(f"Hedging £{millions}m of {name}s",
               f"{ui.money(dv01)} per bp. Unhedged, it makes or loses {ui.money(before)} on a normal day.")
    ui.table([{"Hedge": h, "DV01 to trade": f"{r.ratio:.0%}", "£m": f"{r.millions:.1f}", "Cost": ui.money(r.cost),
               "Normal day after": ui.money(r.left), "Risk removed": f"{r.removed:.0%}"} for h, r in choices.iterrows()], hide=("£m",))
    ui.source("DV01 to trade is the ratio that leaves least risk, as a share of the DV01 you hold: covariance over variance, from "
              f"{market.days} days of real moves. The future is modelled on the 10-year gilt.")

    ui.section("The same choice over a week of trading", "Every hedge is used once the hedge you need reaches the trigger.")
    trigger = st.segmented_control("Trigger, £ per bp", [10_000, 25_000, 50_000], default=25_000, format_func=lambda t: f"{t:,}") or 25_000
    runs = live.experiment("what_to_hedge_with", p, market, WEEKS, trigger=trigger)
    ui.risk_and_return(runs, joined=False, key="what")
    same, matched, best = (runs[n] for n in ("The same bonds and swaps", "Long gilt future, DV01 matched", "Long gilt future, least risk"))
    follow = float((market.cov[flow.FUTURE, :-1] / market.cov[flow.FUTURE, flow.FUTURE]).mean())
    ui.read(f"Trading out in the same bonds and swaps cuts the standard deviation to {ui.short(same['std'])}, but costs "
            f"{ui.short(-same['buckets']['hedge'])} a week. Futures sized for least risk cost {ui.short(-best['buckets']['hedge'])} and "
            "leave you with moves between maturities, and between gilts and swaps."
            + (f" Matching the DV01 does worse. The bonds and swaps you trade moved {follow:.0%} as much as the future over the last "
               "year, so matching over-hedges. The pricing model then thinks you are on the other side, and pays up for more of what "
               "you already hold." if matched["std"] > 1.1 * best["std"] and follow < 1 and p.model == flow.AVELLANEDA_STOIKOV else ""))
    results(runs, "Hedge with")

elif question == "How many dealers":
    runs = live.experiment("how_many_dealers", p, market, WEEKS)
    ui.section("More dealers, thinner margins", "bp per trade won, by number of dealers the client asks, including you")
    frame = pd.DataFrame({"What you charge": {n + 1: r["charged_bp"] for n, r in runs.items()},
                          "What you keep": {n + 1: r["kept_bp"] for n, r in runs.items()}})
    fig = ui.lines(frame, fmt=".2f", suffix="bp")
    fig.update_traces(mode="lines+markers", marker_size=7)
    fig.update_xaxes(dtick=1)
    fig.update_yaxes(rangemode="tozero")
    ui.chart(fig, 320, key="dealers")
    few, many = runs[1], runs[max(runs)]
    ui.read(f"Against one other dealer you charge {few['charged_bp']:.2f}bp and keep {few['kept_bp'] / few['charged_bp']:.0%} of it. "
            f"Against {max(runs)} others, you charge {many['charged_bp']:.2f}bp and keep {many['kept_bp'] / many['charged_bp']:.0%}. The gap is "
            "the winner's curse: you win most often when your own mid is wrong in the client's favour.")
    results({f"{n + 1} dealers": r for n, r in runs.items()}, "Client asks")

else:
    runs = live.experiment("how_to_quote", p, market, WEEKS)
    ui.section("Three ways to quote", "The same margin each time. Only the lean against your position changes.")
    ui.risk_and_return(runs, joined=False, key="quote")
    lean, fixed = runs[flow.AVELLANEDA_STOIKOV], runs[flow.FIXED]
    ui.read(f"Avellaneda-Stoikov leans against the risk of the whole curve. It makes {ui.short(lean['mean'])} a week with a standard "
            f"deviation of {ui.short(lean['std'])}. A fixed margin makes {ui.short(fixed['mean'])} with {ui.short(fixed['std'])}. "
            "The desk lean only looks at net DV01, which the futures hedge already keeps small, so it does little about the curve "
            "risk that is left.")
    results(runs, "Model")

ui.source("These use the settings from the flow simulator. Clients, rival quotes and yield moves are simulated, so this shows how the "
          "rules compare. It says nothing about whether a strategy would make money in real markets.")
