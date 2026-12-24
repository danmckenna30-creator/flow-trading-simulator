import numpy as np
import pandas as pd
import streamlit as st

from algo_lab import gilts, periods, trend
from terminal import feeds, ui

history = periods.period(feeds.gilt_history(), "build")
yields = history["10Y"]
profit = gilts.daily_profit(history, feeds.sonia_history())
drift, decision = trend.drift(yields).dropna(), trend.decide(yields)
noise = float(yields.diff().std() * 100)
left_by_noise = noise / np.sqrt(trend.LOOKBACK)
score = trend.signal_to_noise(yields)


@st.cache_data(show_spinner=False)
def coin_tosses(days: int, lookback: int):
    return trend.range_from_noise(pd.Series(np.zeros(days)), lookback)


low, high = coin_tosses(len(yields), trend.LOOKBACK)

ui.page("Trend algo", "Steps 1 and 2 of 5")
ui.read("The question: can filtering out the noise make money in 10-year gilts? There's no answer yet. So far the algo can work out "
        "what a day was worth, and decide whether to buy or sell.")

ui.section("1. Turn yields into profit", f"What holding 10-year gilts made, % of the amount held, added up from {profit.index[0]:%B %Y}")
steps = pd.DataFrame({"Yield moves only": profit["price"], "Plus interest": profit["price"] + profit["interest"],
                      "Minus borrowing costs": profit["total"]}).cumsum()
ui.chart(ui.lines(steps, fmt=".1f", suffix="%"), 270, key="profit")
ui.source("When a yield falls, the gilt is worth more. You also earn interest, and pay SONIA on the money you borrowed to buy it. The "
          "green line is what the algo has to beat: buying once and doing nothing.")

ui.section("2. Filter out the noise", f"The average daily move over the last {trend.LOOKBACK} days, bp. Below zero, yields are falling, so buy")
fig = ui.lines(pd.DataFrame({"Selling": drift.clip(lower=0), "Buying": drift.clip(upper=0)}), [ui.ORANGE, ui.BLUE], fmt=".2f", suffix="bp")
fig.update_traces(fill="tozeroy", line_width=1)
for level in (-left_by_noise, left_by_noise):
    fig.add_hline(y=level, line=dict(color=ui.INK, width=1, dash="dash"))
fig.add_hline(y=0, line=dict(color=ui.RULE, width=1))
ui.chart(fig, 270, key="filter")
ui.source("Dashed lines: how far the average typically strays on pure noise, with no trend at all.")
ui.strip([("Noise each day", f"{noise:.1f}bp", "How much yields wobble"),
          ("After the filter", f"{score * left_by_noise:.2f}bp", "What is left"),
          ("From pure noise", f"{left_by_noise:.2f}bp", "What coin tosses would leave"),
          ("Changes its mind", f"{trend.switches(decision)} times", f"Every {len(decision) / trend.switches(decision):.0f} trading days or so")])
if score <= high:
    ui.read(f"What comes out of the filter is {score:.2f} times the size you'd expect from coin tosses, and coin tosses land between "
            f"{low:.2f} and {high:.2f}. So over these years, 10-year gilts didn't trend any more than chance would.")
else:
    ui.read(f"What comes out of the filter is {score:.2f} times the size you'd expect from coin tosses, which land between {low:.2f} and "
            f"{high:.2f}. So over these years, 10-year gilts trended more than chance would.")

ui.section("What it decided", "10-year gilt yield, %")
line = yields.reindex(decision.index)
ui.chart(ui.lines(pd.DataFrame({"Buying": line.where((decision > 0) | (decision.shift(-1) > 0)),
                                "Selling": line.where((decision < 0) | (decision.shift(-1) < 0))}), suffix="%"), 270, key="decision")

ui.section("What's left to build")
ui.table([{"Step": "3. Trade smaller when it's noisy", "Why": "So the risk stays about the same"},
          {"Step": "4. Trade a day late and pay costs", "Why": "It can't use news it wouldn't have had, and trading isn't free"},
          {"Step": "5. Test on data it hasn't seen", "Why": "Otherwise it might only have learned the noise"}], left=("Why",))
ui.source(f"No profit is shown for the algo yet, because without steps 3 and 4 it would flatter. Data stops at {periods.BUILD_END:%B %Y} on "
          "purpose. The rest is kept back for testing. Yields from the Bank of England, SONIA through FRED.")
