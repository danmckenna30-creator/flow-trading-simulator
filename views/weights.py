import json

import numpy as np
import pandas as pd

from algo_lab import simple, weights
from terminal import feeds, ui

new = json.loads((feeds.DATA / "weights_test.json").read_text())["build"]         # run once, on 2 January 2027
old = json.loads((feeds.DATA / "simple_test.json").read_text())["build"]
ok = simple.passed(new)

ui.page("New momentum weights", "Finished")
ui.read("The question: does momentum work better if recent weeks count most and old days fade out? The rule in your trading account counts every day "
        "of the last year the same, then drops it. So a signal can come from an old day leaving, and not from anything new.")

ui.section("How much each day counts", "What one normal day adds to strength as it gets older")
days = np.arange(361)
w = weights.weights(5000)
frame = pd.DataFrame({"New weights": w[:361] / np.sqrt((w ** 2).sum()), "Old rule": np.where(days < simple.LOOKBACK, 1 / np.sqrt(simple.LOOKBACK), 0)}, days)
ui.chart(ui.lines(frame, [ui.BLUE, ui.MUTED], fmt=".3f"), 260, key="weights_shape", x="{} trading days ago")
ui.source(f"The new one peaks {w.argmax()} trading days back. It also counts any single day as {weights.CAP:.0f} normal days at most, so one piece of news can't set off a signal.")

ui.section("Did it work?", f"{new['trades']} trades in 13 commodities, to the end of 2014, after costs")
ui.result("Passed." if ok else "Failed.", f"It made {ui.money(new['total'])}, but that isn't far enough from luck." if not ok else f"It made {ui.money(new['total'])}.",
          "up" if ok else "down")
ui.table([{"To pass": "Makes money after costs", "Needed": "Above £0", "New weights": ui.money(new["total"]), "Old rule": ui.money(old["total"])},
          {"To pass": "Beats the same trades on random dates", "Needed": "95%", "New weights": f"{new['beats']:.0%}", "Old rule": f"{old['beats']:.0%}"},
          {"To pass": "Chance there's no real profit", "Needed": "Under 5%", "New weights": f"{new['chance_of_nothing']:.0%}", "Old rule": f"{old['chance_of_nothing']:.0%}"}])
ui.section("Next to the old rule")
ui.table([{"": label, "New weights": show(new), "Old rule": show(old)} for label, show in
          {"Trades": lambda t: str(t["trades"]), "Trades that made money": lambda t: f"{t['won']:.0%}", "Typical trade": lambda t: ui.money(t["typical"]),
           "Made by the best five trades": lambda t: ui.money(t["best5"]), "Worst fall along the way": lambda t: ui.money(t["fall"])}.items()])
ui.read("We hoped it would spot trends sooner. On real prices its signals came at about the same time as the old rule's, and it made less from the biggest trends. "
        "Copper in 2002 was a third of the gap. The old rule bought it three months earlier.")

ui.section("Was it just the exact numbers?", "Total made, by how quickly the slow fade and the quick one halve")
got = {(o["slow"], o["quick"]): o["total"] for o in new["others"]}
ui.table([{"Slow fade": f"{a} days", **{f"Quick {b}": (ui.short(got[a, b]), got[a, b]) for b in weights.TRY_QUICK}} for a in weights.TRY_SLOW],
         tones=tuple(f"Quick {b}" for b in weights.TRY_QUICK))
ui.source(f"No. All nine made money, but all nine made less than the old rule's {ui.money(old['total'])}. We don't switch to the best one, because picking it afterwards is overfitting.")
ui.source("We first said these beat 37% and 89% of random dates. Some of the random versions could see the future by mistake, which made them look too good. Fixing that changed the numbers, not the answer.")
ui.source("The rules were written down before the test was run. It failed on the first years, so 2015 onwards was never tested, and the trading account keeps the old rule.")
