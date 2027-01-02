import json

from algo_lab import steady
from terminal import feeds, ui

result = json.loads((feeds.DATA / "steady_test.json").read_text())                # run once, on 2 January 2027
build, others = result["build"], result["others"]
versions, best, ok = build["versions"], build["winner"], result["passed"]
won = versions[best]

ui.page("Steady risk", "Finished")
ui.read("The question: does the momentum rule do better if every trade's size is put right once a month, and it gets out as soon as the year turns against it? "
        "We tried each change on and off, on 20 currencies, bonds and share indexes it had never been tested on.")

ui.section("Which combination did best?", f"{len(steady.VERSIONS)} versions on 20 markets, {build['years']:.0f} years to the end of 2014, after costs")
ui.table([{"Version": name + (" (best)" if name == best else ""), "Sharpe": f"{v['sharpe']:.2f}", "Made": ui.short(v["total"]), "Worst fall": ui.short(v["fall"]), "Trades": str(v["trades"])} for name, v in versions.items()],
         hide=("Trades",))
ui.source("Steady risk puts a trade back to the right size at the end of a month if it's more than 25% out. The new exit gets out once the last year is flat or against the trade. Both does both.")

ui.section("Did it pass?", f"The marks for the best one, {best}")
ui.result("Passed." if ok else "Failed.", "It cleared all three." if ok else "It was close, but it missed one of the three.", "up" if ok else "down")
ui.table([{"To pass": "Makes money after costs", "Needed": "Above £0", "Got": ui.money(won["total"])},
          {"To pass": "Beats random versions that also pick their best of four", "Needed": "95%", "Got": f"{build['beats']:.0%}"},
          {"To pass": "Chance it's luck", "Needed": "Under 5%", "Got": f"{build['luck']:.0%}"}])

ui.section("Did the changes help?", "What each one added to the Sharpe ratio, and where the real figure probably is")
row = lambda c: {"Added": (f"{c['added']:+.2f}", c["added"]), "Could be": f"{c['low']:+.2f} to {c['high']:+.2f}"}
ui.table([{"Change": name} | row(c) for name, c in build["changes"].items()], tones=("Added",))
old, both = (others["All 33"]["versions"][v] for v in ("Old rule", "Both"))
ui.read(f"Not by enough to be sure. What they did do is make it less bumpy. On all 33 markets, the worst fall was {ui.short(abs(old['fall']))} with the old rule and {ui.short(abs(both['fall']))} with both changes. "
        "It made less too, because the biggest winners weren't left to grow.")

ui.section("By kind of market", "Sharpe ratio, for information only")
ui.table([{"Markets": kind, "Old rule": f"{o['versions']['Old rule']['sharpe']:.2f}", "Both": f"{o['versions']['Both']['sharpe']:.2f}"} for kind, o in others.items()])
ui.source("The ideas for both changes came from the commodities, so that row was always going to flatter them. More kinds of market helped the old rule more than either change did.")
ui.source("Two agents wrote the code separately from the same rules, and every day's profit matched. The rules were written before the test. It failed, so 2015 onwards stays unseen.")
