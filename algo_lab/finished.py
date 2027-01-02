"""The experiments that are done: what each one asked, how it went and what it taught us. Newest first.

The numbers come from the stored results. Each one's own page has the full story and works everything out again."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import auction_trade, crowd, momentum, simple

DATA = Path(__file__).resolve().parents[1] / "data"


@dataclass(frozen=True)
class Experiment:
    name: str
    page: str            # its file in views/
    path: str            # its address
    asked: str
    passed: bool
    found: str
    learned: str
    tracking: str = ""   # what's still going on, if anything is


def _stored(name: str) -> dict:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def _pounds(x: float) -> str:
    return f"{'-' if x < 0 else ''}£{abs(x):,.0f}"


def experiments() -> list[Experiment]:
    rides, score = _stored("crowd_test")["early"], _stored("momentum_test")["build"]
    fresh, new, old = _stored("levels_test")["fresh"], _stored("weights_test")["build"], _stored("simple_test")["build"]
    best = rides["ways"][rides["picked"]]
    look = auction_trade.LOOK_BACK
    steadier = _stored("steady_test")
    won = steadier["build"]["versions"][steadier["build"]["winner"]]
    cap, final = _stored("limit_test"), _stored("final_test")
    sooner = _stored("early_test")
    first = sooner["versions"][sooner["winner"]]
    return [
        Experiment("Getting in earlier", "early.py", "getting-in-earlier", "Does the momentum rule work if it gets in much earlier, takes more trades and waits when markets go wild?",
                   sooner["passed"], f"The best of {len(sooner['versions'])} versions beat {sooner['beats']:.0%} of random versions and needed 95%. Since 2015 its Sharpe ratio was {first['since']['sharpe']:.2f}, and it needed 0.30.",
                   "Getting in much earlier made it worse, because short moves turn round before they pay. Waiting for calm helped a little every time, but not enough to matter."),
        Experiment("Safety limit", "limit.py", "safety-limit", "Is the momentum rule better if a trade gets cut back once it's 3 times riskier than when it started?",
                   bool(final["works"] and final["better"]), f"It passed before 2015, where its worst fall was {1 - cap['limit']['fall'] / cap['old']['fall']:.0%} smaller. Then on 2015 to 2026 it beat only {final['beats']:.0%} of random versions, "
                   f"and the worst fall wasn't any smaller.",
                   "All its early cuts came from one boom. One big event can make an idea look good in lots of markets at once, and it took new years to show it."),
        Experiment("Steady risk", "steady.py", "steady-risk", "Does the momentum rule do better if trades are kept the right size, and it gets out when the year turns?",
                   steadier["passed"], f"On 20 new markets the best version made {_pounds(won['total'])}, but it beat {steadier['build']['beats']:.0%} of random versions and needed 95%.",
                   "Close, but not enough. The changes made the ride much smoother without clearly making it more profitable. Trading more kinds of market helped more than either of them."),
        Experiment("New momentum weights", "weights.py", "momentum-weights", "Does momentum work better if recent weeks count most and old days fade out?",
                   simple.passed(new), f"It beat {new['beats']:.0%} of random versions and needed 95%. It made {_pounds(new['total'])}, and the old rule made {_pounds(old['total'])}.",
                   "It fixed a real flaw, where an old day dropping out could set off a signal. But fixing it didn't make money, so the old rule stays."),
        Experiment("Crowd", "crowd.py", "crowd", "When small investors pile into a share for no clear reason, can you ride it up and get off before it falls?",
                   crowd.passed(best), f"Across {rides['rides']:,} rides, even the best way of getting off lost {abs(best['average']):.1f}% a time.",
                   "Most of the loss was trading costs. Once you can see the crowd, there isn't enough left to pay for getting in and out."),
        Experiment("Momentum", "momentum.py", "momentum", "Can you tell a price move with a good reason behind it from people just chasing?",
                   momentum.passed(score), f"Betting against the chasing lost {abs(score['percent']):.1f}% on an average bet, over {score['bets']} bets.",
                   "It mistook a US drought for people chasing. Stories that build slowly look like chasing if you only know the dates of scheduled news."),
        Experiment("Auctions", "auctions.py", "auctions", "Do bonds get cheaper before a government auction, so you could sell first and buy back on the day?",
                   False, "US yields did rise into auctions, but not by enough to be sure of a profit after costs. In gilts there was nothing.",
                   "A pattern can be there and still not pay. Trying it on a second country is what showed it could be luck.",
                   f"Still being tracked with practice money. First look back is after the {look:%B %Y} auction."),
        Experiment("Levels", "levels.py", "levels", "Can you work out where trend funds have to trade, and get there just before them?",
                   fresh["ways"]["Big switches only"]["beats"] >= .95 and fresh["chance_of_nothing"] < .05,
                   "The map of where they trade works. But on markets we hadn't looked at, prices did nothing when they got there.",
                   "Knowing what big players will do isn't the same as making money from it. It looked good until the fair test."),
        Experiment("Trend algo", "trend.py", "trend", "Can filtering out the noise make money in 10-year gilts?",
                   False, "It beat buying and holding in its final exam, but the profit was small enough to be luck.",
                   "One burst around the 2022 mini-budget did the work. One good patch isn't an edge."),
    ]
