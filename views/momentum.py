import json

import numpy as np

from algo_lab import momentum
from terminal import adapt_box, feeds, live, ui

test = json.loads((feeds.DATA / "momentum_test.json").read_text())["build"]       # run once, on 24 December 2026
ok = momentum.passed(test)

ui.page("Momentum", "Finished")
ui.read("The question: can you tell a price move with a good reason behind it from people just chasing? Each commodity's last month gets a "
        "score. 0 means it came with news, big funds got in first and it isn't crowded. 100 means people are chasing.")

# ── Today ──────────────────────────────────────────────────────────────────

readings, dates = [], feeds.news_dates()
for market, (prices, held) in live.commodity_history(momentum.MARKETS).items():
    try:
        readings.append(momentum.now(prices, held, market, dates))
    except (IndexError, ValueError, KeyError):       # not enough history came back
        continue
readings = [r for r in readings if not np.isnan(r["score"])]


def verdict(r) -> str:
    return "Small move" if not r["big"] else "Chasing" if r["score"] >= momentum.CHASING else \
        "Good reason" if r["score"] <= momentum.REASON else "In between"


if readings:
    newest = max(r["date"] for r in readings)
    ui.section("The last month", f"Price change over {momentum.MONTH} trading days, and the score out of 100. Prices to {newest:%d %B %Y}")
    readings.sort(key=lambda r: (not r["big"], -r["score"]))
    ui.table([{"Market": r["market"], "Move": (f"{r['move']:+.1f}%", r["move"]), **{label: f"{r[k]:.0f}" for k, label in momentum.PARTS.items()},
               "Score": f"{r['score']:.0f}", "Reading": verdict(r)} for r in readings],
             left=("Reading",), tones=("Move",), hide=tuple(momentum.PARTS.values()))
    ui.source("Each part is ranked against that market's own past, so 90 means higher than 90% of earlier months. A small move is under half "
              "a normal month, so there isn't much to explain.")
else:
    ui.section("The last month")
    ui.read("Prices or fund positions didn't load, so there are no readings right now.")
if not ok:
    ui.read("Use this to describe a move, not to bet on it. When we tested it, the score didn't tell us what prices would do next.")

# ── The test ───────────────────────────────────────────────────────────────

ui.section("Does betting against the chasing work?", f"{test['bets']} bets in 13 commodities, to 2014. Each held for a month, after costs")
ui.result("Passed." if ok else "Failed.", f"The average bet {'made' if test['percent'] > 0 else 'lost'} {abs(test['percent']):.1f}%, and "
          f"{test['won']:.0%} of them made money.", "up" if ok else "down")
ui.table([{"To pass": "Beat betting against big moves at random", "Needed": "95%", "Got": f"{test['beats']:.0%}"},
          {"To pass": "Chance there's no real profit", "Needed": "Under 5%", "Got": f"{test['chance_of_nothing']:.0%}"}])
ui.table([{"What you could have done": name, "Average result": (f"{v:+.2f}", v)} for name, v in
          {"Bet against chasing moves": test["profit"], **test["others"]}.items()], tones=("Average result",))
ui.source(f"In normal months, so 0.10 is a tenth of a normal month's move. Give or take {test['give']:.2f} for the first row. They're all close "
          "to zero, so the score didn't separate good moves from bad ones.")
ui.section("Where it goes wrong")
ui.read("Its top score before 2015 was wheat in July 2012, at 91 out of 100. But that was the US drought, which is about as good a reason as "
        "you can get. We only have dates for scheduled news, so slow-building stories like weather look like chasing.")

# ── How it works ───────────────────────────────────────────────────────────

ui.section("How the score works", "Three parts that count equally, all measured in the direction of the move")
ui.table([{"Part": "No news", "High when": "Most of the move came on days with no Fed decision, US inflation, US jobs, oil or gas stocks, or "
                                           "sudden jump"},
          {"Part": "Nobody first", "High when": "Big funds weren't already heading that way the month before, beyond what trend-following explains"},
          {"Part": "Crowded", "High when": "Funds hold far more than their average over the last year"}], left=("High when",))
ui.source("The rules were written down before the test was run. It failed on the first years, so 2015 onwards was never tested. Prices from "
          "Yahoo Finance, positions from the CFTC, news dates from the Federal Reserve and the Bureau of Labor Statistics.")

adapt_box.show("Momentum")
