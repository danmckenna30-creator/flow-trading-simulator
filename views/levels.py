import json

import numpy as np
import pandas as pd
import streamlit as st

from algo_lab import fund_match, level_test, levels
from terminal import adapt_box, feeds, live, ui

yields = live.rates()[0]["10Y"].dropna()
table = feeds.fund_positions()


@st.cache_data(show_spinner=False)
def recipe(newest: pd.Timestamp):
    early, late = table[table["date"] <= fund_match.FIT_END], table[table["date"] > fund_match.FIT_END]
    mix = fund_match.find_mix(early)
    equal = pd.Series(1 / len(mix), mix.index)
    return (mix, fund_match.match(early, mix), fund_match.match(late, mix), fund_match.placebo(late, mix),
            fund_match.match(late, equal).mean())


mix, before, since, fake, equal = recipe(table["date"].max())
now, levels_now = yields.iloc[-1], levels.level_map(yields, mix)
nearest = levels_now["away"].abs().idxmin()
near = levels_now.loc[nearest]
usual = float(yields.diff().tail(60).std() * 100)

ui.page("Levels", "Finished")
ui.read("The question: do trend funds have to trade at levels we can work out, and could you get there just before them? This page maps where "
        "they'd switch sides in 10-year gilts, checks the map against what funds really hold, and tests whether prices move when they switch.")

# ── The map ────────────────────────────────────────────────────────────────

ui.section("Where trend funds would switch", f"10-year gilt yield, %, and the next day's levels. Yields to {yields.index[-1]:%d %B %Y}")
recent = yields.tail(250)
fig = ui.lines(recent.to_frame("Yield"), suffix="%")
low, high = min(recent.min(), levels_now["level"].min()), max(recent.max(), levels_now["level"].max())
gap, last = (high - low) * 0.075, np.inf
for days, row in levels_now.iterrows():
    fig.add_shape(type="line", x0=recent.index[0], x1=recent.index[-1], y0=row["level"], y1=row["level"],
                  line=dict(color=ui.ORANGE, width=1 + 5 * row["share"], dash="dot"))
    last = min(row["level"], last - gap)       # keep close labels apart
    fig.add_annotation(x=1, xref="paper", y=last, text=f"{days} days, {row['level']:.2f}%", showarrow=False, xanchor="left", xshift=4,
                       font=dict(color=ui.INK, size=12))
fig.update_yaxes(range=[min(low, last) - gap, high + gap])
ui.chart(fig, 340, legend=False, key="map", right=104)
ui.table([{"Look-back": f"{days} days", "Switch at": f"{r['level']:.2f}%", "Away": f"{r['away']:+.0f}bp",
           "Share": f"{r['share']:.0%}", "Now": r["holding"].split()[0]} for days, r in levels_now.iterrows()], left=("Now",))
ui.read(f"The nearest level is {near['level']:.2f}%, {abs(near['away']):.0f}bp {'above' if near['away'] > 0 else 'below'} the last yield. "
        f"A normal day's move is about {usual:.0f}bp. If the yield {'rose' if near['away'] > 0 else 'fell'} through it, funds looking back "
        f"{nearest} days would switch from {near['holding'].lower()} to {'short' if near['away'] > 0 else 'long'}. That's about "
        f"{near['share']:.0%} of trend money.")
ui.source("Share is how much trend money follows that look-back. Long means they own gilts, short means they've sold them. Thicker lines mean "
          "more money. The levels move every day, because the day each fund compares with moves too.")

# ── Is it real? ────────────────────────────────────────────────────────────

ui.section("Does the map match what funds really do?", "Managed money, longs minus shorts, % of all open contracts. Weekly")
market = st.selectbox("Market", list(since.index), index=list(since.index).index("Copper"))
rows = table[table["market"] == market].set_index("date")
guess = fund_match.holdings(table, mix)[table["market"] == market].to_numpy()
fig = ui.lines(pd.DataFrame({"What funds really held": rows["held"] * 100, "What our map says": guess * 100}, index=rows.index), fmt=".0f", suffix="%")
fig.add_vline(x=fund_match.FIT_END, line=dict(color=ui.RULE, width=1, dash="dash"))
fig.add_annotation(x=fund_match.FIT_END, y=1, yref="paper", text="Not used to find the mix", showarrow=False, xanchor="left", xshift=5,
                   font=dict(color=ui.INK))
ui.chart(fig, 300, key="check")
ui.strip([("Match since 2019", f"{since.mean():.2f}", "1 is perfect, 0 is no link"),
          ("Best placebo", f"{fake.max():.2f}", f"Out of {len(fake):,}, using the wrong years"),
          ("Explains", f"{since.mean() ** 2:.0%}", "Of the ups and downs in holdings"),
          ("Markets", f"{len(since)}", "The same mix for all of them")])
ui.table([{"Market": m, "To 2018": f"{before[m]:.2f}", "Since 2019": f"{since[m]:.2f}"} for m in since.sort_values(ascending=False).index])
ui.read("The mix was found on 2006 to 2018 and then left alone. "
        + ("It has matched just as well since, so big money managers really do trade a lot like this. "
           if since.mean() > before.mean() - 0.05 else "It has matched less well since. ")
        + f"Splitting the money equally between the five types scores {equal:.2f}, so treat the exact shares as rough.")
ui.source("The big assumption: nobody publishes what funds hold in gilts, so we assume they trade gilts the way they trade these markets. "
          "Positions from the CFTC. Futures prices from Yahoo Finance. Gilt yields from the Bank of England.")

# ── Does the price move? ───────────────────────────────────────────────────

test = json.loads((feeds.DATA / "levels_test.json").read_text(encoding="utf-8"))
build, mock = test["build"], test["mock"]
ui.section("Does the price keep going when funds switch?", f"The same seven markets, over the {level_test.AHEAD} days after a switch. "
                                                           "The day of the switch doesn't count")


def beats(result, way):
    share = result["ways"][way]["beats"]
    return ">99%" if share > 0.99 else f"{share:.0%}"


ui.table([{"What counts": way, "2000 to 2014": f"{build['ways'][way]['percent']:+.2f}%", "Beats": beats(build, way),
           "2015 to 2019": f"{mock['ways'][way]['percent']:+.2f}%", "Beats ": beats(mock, way)} for way in level_test.WAYS])
ui.source("The % is the average move the funds' way, before costs. Beats is how many of 500 sets of fake levels it did better than. Fake levels "
          "sit nearby, where no funds are waiting.")
main, big = level_test.WEIGHTED, level_test.BIG_ONLY
ui.read(f"\"{main}\" was the main test, set before running anything. It passed the first years but not the second, so it failed. \"{big}\" "
        "beat the fakes both times, so it got one fair test on markets nobody had looked at.")

fresh = test["fresh"]
result = fresh["ways"][big]
passed = result["beats"] >= 0.95 and fresh["chance_of_nothing"] < 0.05
ui.section("The fair test", f"Big switches only, on {', '.join(list(fresh['match'])[:-1]).lower()} and {list(fresh['match'])[-1].lower()}, to 2019")
ui.result("Passed." if passed else "Failed.", f"Prices moved {result['percent']:+.2f}% the funds' way on average over {level_test.AHEAD} days. "
          "In plain terms, " + ("they kept going." if passed else "nothing happened."), "up" if passed else "down")
ui.table([{"To pass": "Beat the fake levels", "Needed": "95%", "Got": f"{result['beats']:.0%}"},
          {"To pass": "Chance there's no real effect", "Needed": "Under 5%", "Got": f"{fresh['chance_of_nothing']:.0%}"}])
ui.read(f"So the good result on the first seven markets was most likely luck. The map itself still works: in these new markets it matches what "
        f"funds really held with a score of {np.mean(list(fresh['match'].values())):.2f}, against {fresh['best_placebo']:.2f} for the best "
        "placebo. We can tell where funds trade, but not make money from it this way.")
ui.source(f"A big switch is a day when at least {level_test.BIG:.0%} of trend money has to change sides. There were {fresh['big_days']:,} in this "
          "test. How prices behaved from 2020 onwards was never tested.")

adapt_box.show("Levels")
