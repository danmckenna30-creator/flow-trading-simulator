import numpy as np
import pandas as pd
import streamlit as st

from algo_lab import backtest, gilts, periods, trend
from terminal import adapt_box, feeds, ui

everything, sonia = feeds.gilt_history(), feeds.sonia_history()
history = periods.period(everything, "build")
yields = history["10Y"]
results = trend.compare(history, sonia)
scores = {name: backtest.score(r) for name, r in results.items()}
versions = [trend.NORMAL, trend.SMALLER, trend.SIT_OUT]
hold, normal = scores[trend.HOLD], scores[trend.NORMAL]
mock = trend.exam(everything, sonia, "tune")
final = trend.exam(everything, sonia, "final", unlock=True)      # opened once, on 24 December 2026
full = trend.compare(periods.known_by(everything, "final", unlock=True), sonia)
first = results[trend.NORMAL].index[0]


@st.cache_data(show_spinner=False)
def coin_tosses(days: int, lookback: int):
    return trend.range_from_noise(pd.Series(np.zeros(days)), lookback)


def show(results, key, height=300):
    """The profit lines and the table for one stretch of data."""
    ui.chart(ui.lines(pd.DataFrame({n: r["net"].cumsum() for n, r in results.items()}), [ui.BLUE, ui.ORANGE, ui.GREEN, ui.MUTED],
                      fmt=".1f", suffix="%"), height, key=key)
    ui.table([{"": n, "A year": (f"{s['return']:+.1f}%", s["return"]), "Risk a year": f"{s['risk']:.1f}%",
               "Return per risk": f"{s['ratio']:.2f}", "Worst fall": f"{s['worst_fall']:.1f}%", "Costs a year": f"{s['cost']:.2f}%",
               "Time trading": f"{s['invested']:.0%}"} for n, s in ((n, backtest.score(r)) for n, r in results.items())],
             tones=("A year",), hide=("Costs a year", "Time trading", "Risk a year"))


ui.page("Trend algo", "Finished")
ui.read("The question: can filtering out the noise make money in 10-year gilts? The algo buys when yields have been falling and sells when "
        "they've been rising.")

# ── Verdict ────────────────────────────────────────────────────────────────

algo, held = backtest.score(final[trend.NORMAL]), backtest.score(final[trend.HOLD])
tests = trend.passes(algo, held)
ui.section("Verdict", f"Profit after costs, % of one unit, added up. {first:%B %Y} to {periods.FINAL_END:%B %Y}")
ui.result("Passed." if all(tests.values()) else "Failed.",
          f"In the final exam it {'beat' if tests['beats buying and holding'] else 'did not beat'} buying and holding. It made "
          f"{algo['return']:.1f}% a year, {'more than' if tests['more than luck could explain'] else 'but'} luck alone could explain about "
          f"{algo['luck']:.0f}%.", "up" if all(tests.values()) else "down")
fig = ui.lines(pd.DataFrame({"Trend algo": full[trend.NORMAL]["net"].cumsum(), trend.HOLD: full[trend.HOLD]["net"].cumsum()}),
               [ui.BLUE, ui.MUTED], fmt=".1f", suffix="%")
for when, label in ((periods.BUILD_END, "Mock exam"), (periods.TUNE_END, "Final exam")):
    fig.add_vline(x=when, line=dict(color=ui.RULE, width=1, dash="dash"))
    fig.add_annotation(x=when, y=1, yref="paper", text=label, showarrow=False, xanchor="left", xshift=5, font=dict(color=ui.INK))
lines = pd.concat([full[n]["net"].cumsum() for n in (trend.NORMAL, trend.HOLD)])
fig.update_yaxes(range=[lines.min() - 5, lines.max() + 15])      # room for the exam labels
ui.chart(fig, 320, key="verdict")
rows = []
for label, stretch in (("Built on", results), ("Mock exam", mock), ("Final exam", final)):
    a, h, when = backtest.score(stretch[trend.NORMAL]), backtest.score(stretch[trend.HOLD]), stretch[trend.NORMAL].index
    rows.append({"": label, "Dates": f"{when[0]:%b %Y} to {when[-1]:%b %Y}", "Trend algo": (f"{a['return']:+.1f}%", a["return"]),
                 "Buy and hold": (f"{h['return']:+.1f}%", h["return"]), "Luck, give or take": f"{a['luck']:.0f}%"})
ui.table(rows, left=("Dates",), tones=("Trend algo", "Buy and hold"), hide=("Dates",))
net = final[trend.NORMAL]["net"]
burst = net.loc["2022-08":"2022-09"].sum()
ui.read(f"One burst did the work. August and September 2022, when gilts sold off around the mini-budget, made {burst:.0f}%. The rest of the "
        f"final exam {'lost' if net.sum() < burst else 'made'} {abs(net.sum() - burst):.0f}%.")
ui.source("% a year, after costs. To pass, it had to beat buying and holding on return per risk and make more than luck could explain. Those "
          "rules were written down before either exam.")

# ── Choosing a version ────────────────────────────────────────────────────────────────

ui.section("Three ways to handle noise", f"Profit after costs, % of one unit, added up. {first:%B %Y} to {yields.index[-1]:%B %Y}")
show(results, "result")
ui.source(f"Return per risk is the fair comparison: yearly return divided by how much it swings. Luck alone could move any of these by about "
          f"{normal['luck']:.0f}% a year.")
beat = [n for n in versions if scores[n]["ratio"] > hold["ratio"]]
clear = [n for n in versions if scores[n]["return"] > scores[n]["luck"]]
ui.read(("None of the three beat buying and doing nothing. " if not beat else f"{' and '.join(beat)} beat buying and doing nothing. ")
        + ("None made enough to rule out luck, and the gaps between them are small enough to be luck too."
           if not clear else f"{' and '.join(clear)} made more than luck would explain."))

days, winner = mock[trend.NORMAL].index, trend.best(mock)
marks = {n: backtest.score(r) for n, r in mock.items()}
ui.section("Three ways, mock exam", f"The same rules on data it hadn't seen. {days[0]:%B %Y} to {days[-1]:%B %Y}")
show(mock, "mock")
lost = sum(marks[n]["return"] < 0 for n in versions)
ui.read(("All three lost money. " if lost == 3 else f"{lost} of the three lost money. " if lost else "All three made money. ")
        + f"\"{winner}\" had the best return per risk, so it was the only one to sit the final exam.")
ui.source(f"Over only {marks[winner]['years']:.1f} years, luck could move these by about {marks[winner]['luck']:.0f}% a year.")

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

ui.section("5. Test on data it hasn't seen")
ui.table([{"Exam": "Mock", "Data": f"{days[0]:%B %Y} to {days[-1]:%B %Y}", "What happens": "All three sit it. The best return per risk goes on"},
          {"Exam": "Final", "Data": f"{periods.TUNE_END + pd.Timedelta(days=1):%B %Y} to {periods.FINAL_END:%B %Y}",
           "What happens": "One version, once"}], left=("Data", "What happens"))
ui.source("Yields from the Bank of England, SONIA through FRED.")

adapt_box.show("Trend")
