import json

from algo_lab import limit
from terminal import feeds, ui

result = json.loads((feeds.DATA / "limit_test.json").read_text())                # both run once, on 2 January 2027
final = json.loads((feeds.DATA / "final_test.json").read_text())
old, new, info, years = result["old"], result["limit"], result["info"], result["years"]
ok = result["works"] and result["better"]

ui.page("Safety limit", "Finished")
ui.read("The question: is the momentum rule better if a trade is left alone until it's 3 times riskier than when it started, and then cut back to 3? "
        f"Nothing about when to buy or sell changes. It passed on {len(new['markets'])} new markets before 2015, so it got one go at 2015 to 2026.")

then, now, done = final["old"], final["limit"], final["works"] and final["better"]
ui.section("The final test", f"Old rule or safety limit on {final['count']} markets, 2015 to 2026, after the cheap costs")
ui.result("Passed." if done else "Failed.", "It works, and it's better than the old rule." if done else "The rule didn't make real money, and the limit didn't make it safer.", "up" if done else "down")
ui.table([{"Version": name, "Sharpe": f"{v['sharpe']:.2f}", "Made": (ui.short(v["total"]), v["total"]), "Worst fall": ui.short(v["fall"]), "Trades that won": f"{v['won']:.0%}"}
          for name, v in (("Old rule", then), ("Safety limit", now))], tones=("Made",), hide=("Trades that won",))
ui.source(f"The safety limit beat {final['beats']:.0%} of random versions and needed 95%. That's what you'd get from guessing. Chance it's luck: {final['luck']:.0%}, and it needed under 5%.")
ui.table([{"Markets": kind, "Old rule": (ui.short(r["old"]["total"]), r["old"]["total"]), "Safety limit": (ui.short(r["limit"]["total"]), r["limit"]["total"])} for kind, r in final["info"]["kinds"].items()],
         tones=("Old rule", "Safety limit"))
ui.read("Everything below is the earlier test, on prices up to the end of 2014. It shows how good something can look before the final test.")

ui.section("Old rule or safety limit?", f"{len(new['markets'])} new markets, {years:.0f} years to the end of 2014, after the cheap costs")
ui.table([{"Version": name, "Sharpe": f"{v['sharpe']:.2f}", "Made": ui.short(v["total"]), "Worst fall": ui.short(v["fall"])} for name, v in (("Old rule", old), ("Safety limit", new))])
ui.source(f"Both make the same {new['trades']} trades. The limit cut {new['cuts']} times.")

ui.section("Did it pass back then?", "Two questions, with the marks written down first")
ui.result("Passed." if ok else "Failed.", "It works, and it's better than the old rule." if ok else "It missed at least one mark.", "up" if ok else "down")
ui.table([{"To pass": "Makes money after costs", "Needed": "Above £0", "Got": ui.money(new["total"])},
          {"To pass": "Beats random versions of itself", "Needed": "95%", "Got": f"{result['beats']:.0%}"},
          {"To pass": "Chance it's luck", "Needed": "Under 5%", "Got": f"{result['luck']:.1%}"},
          {"To pass": "Smaller worst fall than the old rule", "Needed": "10% smaller", "Got": f"{1 - new['fall'] / old['fall']:.0%} smaller"},
          {"To pass": "Keeps the profit", "Needed": "90% of it", "Got": f"{new['total'] / old['total']:.0%}"},
          {"To pass": "Sharpe ratio no lower", "Needed": f"{old['sharpe']:.2f}", "Got": f"{new['sharpe']:.2f}"}])

ui.section("The catch", "All of the profit, added up, came before 2008")
part = info["stretches"]
ui.table([{"Years": name.capitalize(), "Old rule": (ui.short(part[name]["old"]["total"]), part[name]["old"]["total"]), "Safety limit": (ui.short(part[name]["limit"]["total"]), part[name]["limit"]["total"])}
          for name in part], tones=("Old rule", "Safety limit"))
ui.read("Every cut on these markets was between 2004 and 2008, on trades from the same long boom. So this is one big event seen in many markets, not lots of separate proof. "
        "Without 2008 the limit makes slightly less than the old rule. Think of it as insurance.")

ui.section("What it would cost a small pot", "A year on £10,000, at the trading account's normal size")
ui.table([{"Way of holding": name, "Old rule": ui.money(limit.on_a_pot(o["total"], years)), "Safety limit": ui.money(limit.on_a_pot(n["total"], years))}
          for name, o, n in (("Dated bets or futures", old, new), ("Daily spread bets", info["dear"]["old"], info["dear"]["limit"]))])
ui.source("Dated bets cost about 0.2% a year and daily ones 3.4%, or 1.5% for currencies. But the smallest dated bets are far too big for a pot this size. Costs were looked up in January 2027.")

ui.section("Does the exact limit matter?", "For information only")
ui.table([{"Limit": f"{float(x):.0f} times", "Sharpe": f"{v['sharpe']:.2f}", "Made": ui.short(v["total"]), "Worst fall": ui.short(v["fall"])} for x, v in sorted((info["limits"] | {"3.0": new}).items())])
many = info["histories"]
ui.source(f"In 2,000 made-up histories mixed from the real ones, the limit had the smaller worst fall {many['smaller_fall']:.0%} of the time. The limit still failed on 2015 to 2026.")
