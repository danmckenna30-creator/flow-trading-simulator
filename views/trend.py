import numpy as np
import pandas as pd
import streamlit as st

from algo_lab import backtest, gilts, periods, trend
from terminal import feeds, ui

history, sonia = periods.period(feeds.gilt_history(), "build"), feeds.sonia_history()
yields = history["10Y"]
results = trend.compare(history, sonia)
scores = {name: backtest.score(r) for name, r in results.items()}
versions = [trend.NORMAL, trend.SMALLER, trend.SIT_OUT]
hold, normal = scores[trend.HOLD], scores[trend.NORMAL]
first = results[trend.NORMAL].index[0]


@st.cache_data(show_spinner=False)
def coin_tosses(days: int, lookback: int):
    return trend.range_from_noise(pd.Series(np.zeros(days)), lookback)


ui.page("Trend algo", "Steps 1 to 4 of 5")
ui.read("The question: can filtering out the noise make money in 10-year gilts? The algo buys when yields have been falling and sells when "
        "they've been rising. This is how it did on the first stretch of data.")

# ── Result ─────────────────────────────────────────────────────────────────

ui.section("Result so far", f"Profit after costs, % of one unit, added up. {first:%B %Y} to {yields.index[-1]:%B %Y}")
ui.chart(ui.lines(pd.DataFrame({n: r["net"].cumsum() for n, r in results.items()}), [ui.BLUE, ui.ORANGE, ui.GREEN, ui.MUTED],
                  fmt=".1f", suffix="%"), 320, key="result")
ui.table([{"": n, "A year": (f"{s['return']:+.1f}%", s["return"]), "Risk a year": f"{s['risk']:.1f}%",
           "Return per risk": f"{s['ratio']:.2f}", "Worst fall": f"{s['worst_fall']:.1f}%", "Costs a year": f"{s['cost']:.2f}%",
           "Time trading": f"{s['invested']:.0%}"} for n, s in scores.items()],
         tones=("A year",), hide=("Costs a year", "Time trading", "Risk a year"))
ui.source(f"Return per risk is the fair comparison: yearly return divided by how much it swings. Luck alone could move any of these by about "
          f"{normal['luck']:.0f}% a year.")
beat = [n for n in versions if scores[n]["ratio"] > hold["ratio"]]
clear = [n for n in versions if scores[n]["return"] > scores[n]["luck"]]
ui.read(("None of the three beat buying and doing nothing. " if not beat else f"{' and '.join(beat)} beat buying and doing nothing. ")
        + ("None made enough to rule out luck, and the gaps between them are small enough to be luck too."
           if not clear else f"{' and '.join(clear)} made more than luck would explain."))

# ── How it works ───────────────────────────────────────────────────────────

profit = gilts.daily_profit(history, sonia)
ui.section("1. Turn yields into profit", f"What holding 10-year gilts made, % of the amount held, added up from {profit.index[0]:%B %Y}")
steps = pd.DataFrame({"Yield moves only": profit["price"], "Plus interest": profit["price"] + profit["interest"],
                      "Minus borrowing costs": profit["total"]}).cumsum()
ui.chart(ui.lines(steps, fmt=".1f", suffix="%"), 250, key="profit")
ui.source("When a yield falls, the gilt is worth more. You also earn interest, and pay SONIA on the money you borrowed to buy it.")

drift, decision = trend.drift(yields).dropna(), trend.decide(yields)
left_by_noise = float(yields.diff().std() * 100) / np.sqrt(trend.LOOKBACK)
score = trend.signal_to_noise(yields)
low, high = coin_tosses(len(yields), trend.LOOKBACK)
ui.section("2. Filter out the noise", f"The average daily move over the last {trend.LOOKBACK} days, bp. Below zero, yields are falling, so buy")
fig = ui.lines(pd.DataFrame({"Selling": drift.clip(lower=0), "Buying": drift.clip(upper=0)}), [ui.ORANGE, ui.BLUE], fmt=".2f", suffix="bp")
fig.update_traces(fill="tozeroy", line_width=1)
for level in (-left_by_noise, left_by_noise):
    fig.add_hline(y=level, line=dict(color=ui.INK, width=1, dash="dash"))
fig.add_hline(y=0, line=dict(color=ui.RULE, width=1))
ui.chart(fig, 250, key="filter")
ui.source(f"Dashed lines: how far the average typically strays on pure noise. What comes out is {score:.2f} times the size coin tosses would "
          f"leave, and they land between {low:.2f} and {high:.2f}. So gilts "
          + ("didn't trend any more than chance would." if score <= high else "trended more than chance would."))

noise = trend.noise(yields).reindex(results[trend.NORMAL].index)
out = trend.positions(yields)[trend.SIT_OUT].reindex(noise.index) == 0
ui.section("3. Handle the noisy times", f"How much yields wobbled a day over the last {trend.NOISE_DAYS} days, bp")
fig = ui.lines(pd.DataFrame({"Normal enough": noise.where(~out | ~out.shift(-1, fill_value=False)),
                             "Noisiest quarter so far": noise.where(out)}), fmt=".1f", suffix="bp")
fig.add_hline(y=trend.USUAL_NOISE, line=dict(color=ui.INK, width=1, dash="dash"))
fig.update_yaxes(rangemode="tozero")
ui.chart(fig, 250, key="noise")
ui.table([{"Version": trend.NORMAL, "What it does": "Always one unit"},
          {"Version": trend.SMALLER, "What it does": f"{trend.USUAL_NOISE:.0f}bp divided by the noise, so half a unit when it's twice as jumpy. "
                                                      f"Never more than {trend.BIGGEST:.0f} units"},
          {"Version": trend.SIT_OUT, "What it does": "One unit, but nothing on the orange days"}], left=("What it does",))

ui.section("4. Trade a day late and pay costs")
ui.table([{"When": "Monday's close", "What happens": "The algo sees the yield and decides"},
          {"When": "Tuesday's close", "What happens": f"It trades, and pays {backtest.COST_BP}bp"},
          {"When": "Wednesday's close", "What happens": "The first day that counts as profit or loss"}], left=("What happens",))
ui.source("In real life you'd trade at Tuesday's open. The Bank of England only publishes one yield a day, so the next close is the next real "
          "price. For a filter this slow it barely matters. The cost is the gap between the buying and selling price, about what the flow "
          "simulator charges.")

ui.section("5. Test on data it hasn't seen", "Not done yet")
ui.source(f"Everything here stops at {periods.BUILD_END:%B %Y} on purpose. The rest is kept back, so the algo can't learn from it by accident. "
          "Yields from the Bank of England, SONIA through FRED.")
