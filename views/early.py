import json

from algo_lab import early
from terminal import feeds, ui

result = json.loads((feeds.DATA / "early_test.json").read_text())                # run once, on 2 January 2027
versions, best, ok = result["versions"], result["winner"], result["passed"]
won = versions[best]
cell = lambda x: (ui.short(x), x)

ui.page("Getting in earlier", "Finished")
ui.read("The question: would the momentum rule work if it got in much earlier and took lots more trades, with the safety limit on, and waiting whenever a market goes wild? "
        f"We tried {len(versions)} versions on {result['count']} markets from 2000 to 2026.")

ui.section("Did it pass?", f"The marks for the best one: {best[0].lower() + best[1:]}")
ui.result("Passed." if ok else "Failed.", "It earned a go at prices from before 2000." if ok else "Nothing worked well enough after 2015, so this is the end for this rule.", "up" if ok else "down")
ui.table([{"To pass": "Makes money before 2015", "Needed": "Above £0", "Got": ui.short(won["before"]["total"])},
          {"To pass": "Sharpe ratio since 2015", "Needed": f"{early.LEAST:.2f}", "Got": f"{won['since']['sharpe']:.2f}"},
          {"To pass": f"Beats random versions that also pick their best of {len(versions)}", "Needed": "95%", "Got": f"{result['beats']:.1%}"},
          {"To pass": "Chance it's luck", "Needed": "Under 5%", "Got": f"{result['luck']:.1%}"}])

ui.section("Does getting in earlier help?", "All with the safety limit. Going down the table, it gets in sooner")
ui.table([{"Way in": w, "Trades a year": f"{versions[w]['trades'] / result['years']:.0f}", "Before 2015": cell(versions[w]["before"]["total"]), "Since 2015": cell(versions[w]["since"]["total"])} for w in early.WAYS],
         tones=("Before 2015", "Since 2015"))
ui.source("Lower line gets in at half the usual strength. No line is always in. The last three look back six, three and one month instead of a year.")
ui.read("A little earlier was slightly better. Much earlier was worse, because short moves turn round before they've paid for the trade. So more trades meant more losses.")

ui.section("Does waiting for calm help?", "Since 2015, if the last month is at least 1.5 times as volatile as the last year, it waits")
ui.table([{"Way in": w, "Without": cell(versions[w]["since"]["total"]), "With": cell(versions[f"{w}, wait if wild"]["since"]["total"])} for w in early.WAYS], tones=("Without", "With"))
ui.read("Yes, a bit, on all six. But it's a small amount, a lot of it came from 2020, and in 2008 it made most of them worse. It doesn't turn a losing rule into a winning one.")
ui.source(f"At the costs a small pot really pays, the best version lost {ui.short(abs(result['info']['dear'][best]['since']['total']))} since 2015. A second version of the sums matched. Prices from before 2000 stay unseen.")
