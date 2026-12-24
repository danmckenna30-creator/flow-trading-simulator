import streamlit as st

from algo_lab import auctions
from terminal import feeds, ui

yields, sold = feeds.treasury_history()["10Y"], feeds.us_auctions("10Y")


@st.cache_data(show_spinner=False)
def results(newest_yield, newest_auction):
    early, late = sold[sold < auctions.PAPER], sold[sold >= auctions.PAPER]
    return tuple(auctions.test(yields, days) for days in (sold, early, late))


every, early, late = results(yields.index[-1], sold[-1])
shape, moves, each = every["shape"], every["moves"], every["each"]
PARTS = {"rise": "Rise before", "fall": "Fall after", "total": "Both added up"}


def beat(share: float) -> str:
    return ">99%" if share > 0.99 else f"{share:.0%}"


ui.page("Auctions", "Step 2 of 4")
ui.read("The question: do bonds get cheaper before a government auction and bounce after? Banks have to bid, so they may sell similar bonds "
        "first to make room. A cheaper bond means a higher yield, so we're looking for yields that rise into the auction and then fall.")

# ── The shape ──────────────────────────────────────────────────────────────

ui.section("The average auction", f"US 10-year yield, bp above or below where it was {auctions.DAYS} trading days before. "
                                  f"{every['count']} auctions, {every['first']:%B %Y} to {every['last']:%B %Y}")
fig = ui.lines(shape[["real"]].rename(columns={"real": "Real auctions"}), fmt="+.1f", suffix="bp")
for edge, fill, name in (("high", None, ""), ("low", "tonexty", "Where 90% of fake dates land")):
    fig.add_scatter(x=shape.index, y=shape[edge], mode="lines", line=dict(width=0), fill=fill, fillcolor="rgba(154,154,154,.25)", name=name,
                    showlegend=bool(fill), hoverinfo="skip")
fig.data = fig.data[1:] + fig.data[:1]           # draw the real line on top
fig.add_vline(x=0, line=dict(color=ui.RULE, width=1, dash="dash"))
fig.update_xaxes(tickvals=list(shape.index), ticktext=["Auction" if k == 0 else f"{k:+d}" for k in shape.index], title="Trading days")
ui.chart(fig, 320, key="shape")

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

ui.section("Is it still there?", "The same test, split at 2010, because a 2025 paper says the fall after auctions stopped around then")
ui.table([{"": label, "Before 2010": f"{early['moves'][k]:+.1f}bp", "Beats": beat(early["beats"][k]),
           "Since 2010": f"{late['moves'][k]:+.1f}bp", "Beats ": beat(late["beats"][k])} for k, label in PARTS.items()])
gone, stays = late["beats"]["fall"] < 0.95, late["beats"]["rise"] >= 0.95
ui.read(("The fall after auctions has gone. " if gone else "The fall after auctions is still there. ")
        + ("The rise before them is still there." if stays else "The rise before them has gone too."))
ui.source(f"{early['count']} auctions before 2010 and {late['count']} since, so the early numbers are rougher. This split is for information and "
          "wasn't part of the pass mark.")

ui.section("What could still be wrong")
ui.table([{"Worry": "Time of the month", "Why it matters": "10-year auctions are nearly always in the same week of the month, just after the US "
                                                           "jobs report. The rise could be about that week and not the auction"},
          {"Worry": "Costs", "Why it matters": "A couple of bp is small. Trading in and out costs part of it"},
          {"Worry": "One yield a day", "Why it matters": "The auction ends at 1pm in New York and the yield is taken in mid-afternoon, so we "
                                                         "miss what happens in between"}], left=("Why it matters",))
ui.source("Auction dates from the US Treasury. Yields from the Federal Reserve through FRED.")
