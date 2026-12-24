import json

import pandas as pd

from algo_lab import crowd
from terminal import feeds, ui

test = json.loads((feeds.DATA / "crowd_test.json").read_text())["early"]       # run on 24 December 2026
ways, picked, ok = test["ways"], test["picked"], test["passed"]
best = ways[picked]
first, last = pd.Timestamp(test["from"]), pd.Timestamp(test["to"])


def beat(share: float) -> str:
    return ">99%" if share > 0.99 else f"{share:.0%}"


ui.page("Crowd", "Finished")
ui.read("The question: when small investors pile into a share for no clear reason, can you ride it up and get off before it falls? Or bet "
        "against it? We found every time that happened in about a thousand US companies.")

# ── The answer ─────────────────────────────────────────────────────────────

ui.section("What each choice made", f"Average profit per trade, %, compared with similar shares and after costs. {test['rides']:,} rides, "
                                    f"{first:%B %Y} to {last:%B %Y}")
shown = {w: ways[w]["average"] for w in (crowd.NEVER, *crowd.WAYS, crowd.NOW)} | {crowd.AFTER: ways[f"{crowd.AFTER}: {picked}"]["average"]}
ui.bars(pd.Series(shown), suffix="%", key="ways")
ui.result("Passed." if ok else "Failed.", f"The best way of getting off was \"{picked.lower()}\", which "
          f"{'made' if best['average'] > 0 else 'lost'} {abs(best['average']):.1f}% a ride.", "up" if ok else "down")
ui.table([{"To pass": "Beat riding random climbs", "Needed": "95%", "Got": beat(best["beats"])},
          {"To pass": "Chance there's no real profit", "Needed": "Under 5%", "Got": beat(best["chance_of_nothing"])}])
if not ok:
    ui.read("Every choice lost a little, and most of that was the cost of trading. So once you can see small investors have piled in, there isn't "
            "enough left to ride or to bet against.")
ui.source(f"Similar shares are the average of the same sector. A trade costs about {2 * crowd.COST['big']:.1%} in and out for big companies and "
          f"{2 * crowd.COST['smaller']:.1%} for smaller ones. Best means the highest average for its swings. Five ways were compared, so one "
          "could look good by luck, and none did.")

# ── Getting off ────────────────────────────────────────────────────────────

ui.section("Ways of getting off", f"Every ride ends within {crowd.LONGEST} trading days")
ui.table([{"Way": w, "Average": (f"{ways[w]['average']:+.2f}%", ways[w]["average"]), "Bad ride": f"{ways[w]['worst']:.0f}%",
           "Made money": f"{ways[w]['won']:.0%}", "Days on": f"{test['days'][w]:.0f}"} for w in (*crowd.WAYS, crowd.NEVER)],
         tones=("Average",), hide=("Made money",))
ui.read(f"Getting off early did cut the damage. A bad ride lost {abs(ways[crowd.LEAVES]['worst']):.0f}% if you left with the crowd, against "
        f"{abs(ways[crowd.NEVER]['worst']):.0f}% if you never got off. But that's from being in for {test['days'][crowd.LEAVES]:.0f} days "
        "instead of three months, and not from good timing.")
ui.source("A bad ride is one in twenty. In and out sells after a 20% gain and gets back in once the price is up another sixth. Slices sells "
          "a third when the crowd leaves, a third on a 10% slip and a third after two weeks. Days on is until the last part is sold.")

# ── The check ──────────────────────────────────────────────────────────────

ui.section("Big or smaller companies?", "Papers find this works better in smaller ones. Average profit per trade")
size = test["by_size"]
ui.table([{"": w, "Big": (f"{size['big'][w]:+.2f}%", size["big"][w]), "Smaller": (f"{size['smaller'][w]:+.2f}%", size["smaller"][w])}
          for w in (picked, crowd.NEVER, crowd.NOW)], tones=("Big", "Smaller"))
ui.source(f"{size['big']['rides']:,} rides in the S&P 500 and {size['smaller']['rides']:,} in the S&P 400. Those are still mid-sized. The papers' "
          "effects are mostly in much smaller companies.")

# ── How it works ───────────────────────────────────────────────────────────

ui.section("What starts a ride")
ui.table([{"Sign": "Big climb", "Meaning": "Up at least a normal month's move more than its sector, over a month"},
          {"Sign": "No news", "Meaning": "Less than half of that came around a company filing"},
          {"Sign": "Crowd", "Meaning": "Trading away from the exchanges, where most small investors' orders go, is at least double its usual "
                                       "level and growing faster than trading on them"}], left=("Meaning",))
ui.source("Known gap: about 3 in 10 companies from the old lists are missing, mostly because they were bought or went bust and have no price now. The rules were "
          "written down first. The first run compared shares with future index members by mistake, so it was fixed and run again. 2020 onwards "
          "was never tested. Off-exchange trading from FINRA, filings from the SEC, prices from Yahoo Finance, lists from Wikipedia.")
