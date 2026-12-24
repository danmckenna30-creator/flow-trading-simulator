import streamlit as st

from algo_lab import auction_trade, auctions
from terminal import adapt_box, feeds, live, ui

yields, sold = feeds.treasury_history()["10Y"], feeds.us_auctions("10Y")


@st.cache_data(show_spinner=False)
def results(newest_yield, newest_auction):
    early, late = sold[sold < auctions.PAPER], sold[sold >= auctions.PAPER]
    return (*(auctions.test(yields, days) for days in (sold, early, late)),
            auctions.same_week(feeds.treasury_since_1979(), feeds.us_auctions("10Y", "1979-01-01")),
            auction_trade.test(feeds.treasury_history(), feeds.fed_funds(), sold),
            auctions.gilt_test(feeds.gilt_history()["10Y"], feeds.gilt_auctions()))      # run once, on 24 December 2026


every, early, late, week, traded, uk = results(yields.index[-1], sold[-1])
shape, moves, each = every["shape"], every["moves"], every["each"]
PARTS = {"rise": "Rise before", "fall": "Fall after", "total": "Both added up"}


def beat(share: float) -> str:
    return ">99%" if share > 0.99 else f"{share:.0%}"


def dollars(x: float) -> str:
    return f"{'-' if round(x) < 0 else '+'}${abs(x):,.0f}"


def day(d) -> str:
    return f"{d:%a} {d.day} {d:%b %Y}"


def draw(shape, height, key):
    """The average path around real auctions, over the band where fake dates land."""
    fig = ui.lines(shape[["real"]].rename(columns={"real": "Real auctions"}), fmt="+.1f", suffix="bp")
    for edge, fill, name in (("high", None, ""), ("low", "tonexty", "Where 90% of fake dates land")):
        fig.add_scatter(x=shape.index, y=shape[edge], mode="lines", line=dict(width=0), fill=fill, fillcolor="rgba(154,154,154,.25)",
                        name=name, showlegend=bool(fill), hoverinfo="skip")
    fig.data = fig.data[1:] + fig.data[:1]           # draw the real line on top
    if shape.index[-1] > 0:
        fig.add_vline(x=0, line=dict(color=ui.RULE, width=1, dash="dash"))
    fig.update_xaxes(tickvals=list(shape.index), ticktext=["Auction" if k == 0 else f"{k:+d}" for k in shape.index], title="Trading days")
    ui.chart(fig, height, key=key, right=8 if shape.index[-1] > 0 else 34)      # room for the last label


ui.page("Auctions", "Tracking live")
ui.read("The question: do bonds get cheaper before a government auction? Banks have to bid, so they may sell similar bonds first to make "
        "room. If so, you could sell a few days before and buy back on the day.")

# ── Live ───────────────────────────────────────────────────────────────────

overnight, calendar = live.auction_inputs()
trades = auction_trade.live(live.rates()[1], overnight, calendar)
done, open_now, waiting = (trades[trades["status"] == s] for s in ("Closed", "Open", "Waiting"))
net = traded["trades"]["net"]
size = f"${auction_trade.SIZE / 1e6:.0f}m"
ui.section("Live tracker", f"Selling {size} of US 10-year bonds five trading days before each auction, and buying back on the day. "
                           f"Rule frozen on {auction_trade.FROZEN.day} {auction_trade.FROZEN:%B %Y}")
if len(open_now):
    t = open_now.iloc[0]
    ui.result("Open.", f"Sold at {t['in']:.2f}% and due to buy back at the close on {day(t['auction'])}. {dollars(t['dollars'])} so far.",
              ui.tone(t["dollars"]))
elif len(waiting):
    t = waiting.iloc[0]
    ui.result("Next trade.", f"Sell at the close on {day(t['sell'])}. Buy back at the close on {day(t['auction'])}.")
if len(trades):
    rows = [{"Auction": day(t["auction"]), "Sell": f"{t['sell'].day} {t['sell']:%b}", "Status": t["status"],
             "In": "" if t["status"] == "Waiting" else f"{t['in']:.2f}%", "Out": "" if t["status"] == "Waiting" else f"{t['out']:.2f}%",
             "Profit": "" if t["status"] == "Waiting" else (dollars(t["dollars"]), t["dollars"])} for _, t in trades.iterrows()]
    if len(done):
        rows.append({"Auction": f"{len(done)} closed", "Sell": "", "Status": "", "In": "", "Out": f"{done['net'].sum():+.1f}bp",
                     "Profit": (dollars(done["dollars"].sum()), done["dollars"].sum())})
    ui.table(rows, left=("Status",), tones=("Profit",), total=len(done) > 0, hide=("Out",))
ui.read(f"This is practice money. One trade can easily swing {net.std():.0f}bp either way, about ${round(traded['trades']['dollars'].std(), -3):,.0f}, "
        f"and the average we're looking for is {net.mean():.1f}bp. So a few good or bad months won't tell us much."
        + (f" At this size of edge it would take about {round(traded['needed'], -1)} auctions, or {traded['needed'] / 12:.0f} years, to be "
           "fairly sure." if traded["needed"] else ""))
ui.source("Worked out from published yields and the US Treasury's calendar, after costs. Yields come out a day late, so a trade shows up the "
          f"day after. First look back: after the {auction_trade.LOOK_BACK:%B %Y} auction.")

# ── Where it stands ────────────────────────────────────────────────────────

ui.section("What the tests say", "Every pass mark was written down before the test was run")
ui.table([{"Test": "Do yields rise into auctions, then fall?", "Result": "Passed" if auctions.passed(every) else "Failed"},
          {"Test": "Is it the auction, or just that week?", "Result": week["verdict"]},
          {"Test": "Does it make money after costs?", "Result": "Passed" if auction_trade.passed(traded) else "Failed"},
          {"Test": "Does it work on gilt auctions?", "Result": "Passed" if auctions.gilts_passed(uk) else "Failed"}], left=("Result",))
if not auctions.gilts_passed(uk):
    ui.read("So this isn't a trade to put real money on. The tracker carries on anyway, to see how the rule behaves on auctions nobody has "
            "seen yet.")

# ── The shape ──────────────────────────────────────────────────────────────

ui.section("1. The average auction", f"US 10-year yield, bp above or below where it was {auctions.DAYS} trading days before. "
                                  f"{every['count']} auctions, {every['first']:%B %Y} to {every['last']:%B %Y}")
draw(shape, 320, "shape")

passed = auctions.passed(every)
ui.result("Passed." if passed else "Failed.",
          f"Yields rose {moves['rise']:.1f}bp into the auction and fell {moves['fall']:.1f}bp after it. Added up, that beats "
          f"{beat(every['beats']['total'])} of fake dates, with about a {every['chance_of_nothing']:.0%} chance there's no real effect.",
          "up" if passed else "down")
ui.table([{"": label, "Average": f"{moves[k]:+.1f}bp", "Give or take": f"{2 * every['error'][k]:.1f}bp", "Fake dates": f"{every['fake'][k]:+.1f}bp",
           "Beats": beat(every["beats"][k])} for k, label in PARTS.items()], hide=("Fake dates",))
ui.read(f"It's an average, not a rule. The two moves added up to a gain in {(each['total'] > 0).mean():.0%} of auctions, and a typical "
        f"one was {each['total'].std():.0f}bp away from the average, up or down.")
ui.source("To pass, the total had to beat 95% of fakes with less than a 5% chance of no real effect. Both were written down before looking. "
          "There were 1,000 sets of fake dates, each a random day in the same quarter that isn't near a 10-year auction.")

# ── Is it still there? ─────────────────────────────────────────────────────

ui.section("2. Is it still there?", "The same test, split at 2010, because a 2025 paper says the fall after auctions stopped around then")
ui.table([{"": label, "Before 2010": f"{early['moves'][k]:+.1f}bp", "Beats": beat(early["beats"][k]),
           "Since 2010": f"{late['moves'][k]:+.1f}bp", "Beats ": beat(late["beats"][k])} for k, label in PARTS.items()])
gone, stays = late["beats"]["fall"] < 0.95, late["beats"]["rise"] >= 0.95
ui.read(("The fall after auctions has gone. " if gone else "The fall after auctions is still there. ")
        + ("The rise before them is still there." if stays else "The rise before them has gone too."))
ui.source(f"{early['count']} auctions before 2010 and {late['count']} since, so the early numbers are rougher. This split is for information and "
          "wasn't part of the pass mark.")

# ── The same week ──────────────────────────────────────────────────────────

ui.section("3. The auction, or just that week?", "1980 to 2008, when the US only sold 10-years in some months. The rise over the same five days")
ui.table([{"": label, "Months": len(t), "Rise": f"{t['rise'].mean():+.1f}bp", "In normal days' moves": f"{t['size'].mean():+.2f}"}
          for label, t in (("With an auction", week["sold"]), ("Without one", week["none"]))])
ui.result(f"{week['verdict']}.", f"There's a {week['chance_gap']:.0%} chance the gap between them is nothing. It needed to be under 5%.",
          {auctions.AUCTION: "up", auctions.WEEK: "down"}.get(week["verdict"], ""))
if week["chance_sold"] >= 0.05:
    ui.read("The bigger surprise is that yields didn't clearly rise before auctions at all in these years. They were far jumpier back then, "
            "so a small rise could be hiding, but it's a point against the idea.")
ui.source("10-year auctions are nearly always in the same week of the month, often just after the US jobs report, so the rise could belong "
          "to that week. Months without an auction use the same trading day of the month as the nearest auction.")

# ── Costs ──────────────────────────────────────────────────────────────────

ui.section("4. After costs", f"Selling before all {len(net)} auctions since 2005. Average per trade")
parts = {"Yields rising": "move", "Interest paid, less interest earned": "carry", "Getting in and out": "cost", "Left over": "net"}
past = traded["trades"]
ui.table([{"": label, "bp": (f"{(v := past[k].mean()):+.1f}", v), f"On {size}": (dollars((past[k] * past["per_bp"]).mean()), v)}
          for label, k in parts.items()], tones=("bp", f"On {size}"), total=True)
ok = auction_trade.passed(traded)
ui.result("Passed." if ok else "Failed.", f"It made money on {traded['won']:.0%} of trades, but the chance of no real profit is "
          f"{traded['chance_of_nothing']:.0%}. It needed to be under 5%.", "up" if ok else "down")
ui.source(f"When you're short a bond you pay its interest and earn the overnight rate. Costs are {auction_trade.COST_BP}bp each way. Borrowing "
          "a popular bond can cost more than this. These are the same auctions as test 1, so this isn't fresh evidence.")

# ── Gilts ──────────────────────────────────────────────────────────────────

ui.section("5. The fair test on gilts", f"UK 10-year yield, bp above or below where it was {auctions.DAYS} trading days before. {uk['count']} "
                                        f"auctions, {uk['first']:%B %Y} to {uk['last']:%B %Y}")
draw(uk["shape"], 260, "gilts")
ok, rise = auctions.gilts_passed(uk), uk["rise"].mean()
give = 2 * uk["rise"].std() / len(uk["rise"]) ** 0.5
ui.result("Passed." if ok else "Failed.", f"Yields {'rose' if rise > 0 else 'fell'} {abs(rise):.1f}bp on average into gilt auctions, give or "
          f"take {give:.1f}bp. " + ("" if ok else "In plain terms, nothing happened."), "up" if ok else "down")
ui.table([{"To pass": "Beat the fake dates", "Needed": "95%", "Got": f"{uk['beats']:.0%}"},
          {"To pass": "Chance there's no real rise", "Needed": "Under 5%", "Got": f"{uk['chance_of_nothing']:.0%}"}])
if rise + give < moves["rise"]:
    ui.read(f"A rise as big as the US one, {moves['rise']:.1f}bp, would very likely have shown up here. A much smaller one wouldn't. This is an "
            "average yield across many gilts, so if only the gilt being sold gets cheaper, it barely moves.")
ui.source(f"Ordinary gilts with 8 to 12 years left. {uk['count'] - uk['compared']} auctions in mid-2020 were so close together that they have no "
          "quiet day to compare with, so the chart and the first row leave them out. Gilt auctions finish in the morning and the yield is "
          "from the end of the day, so a rise that came and went within the day wouldn't show.")
ui.source("Auction dates from the US Treasury and the UK Debt Management Office. Yields from the Federal Reserve through FRED and the Bank "
          "of England.")

adapt_box.show("Auctions")
