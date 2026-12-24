"""Changing a finished test: it has to be read correctly, drop nothing quietly, match the original, and only follow new trades."""
import json

import numpy as np
import pandas as pd
import pytest

from algo_lab import adapt, adapt_run, ask, crowd, lab, momentum
from terminal import feeds

READS = {
    ("Trend", "why not use a longer look back"): "Look back: 200 trading days.",
    ("Trend", "look back 50 days on gold with no costs"): "Trading costs: none. Look back: 50 trading days. Market: gold.",
    ("Trend", "what if we did it on the S&P 500 but only bought"): "Market: the S&P 500. Side: only buys.",
    ("Trend", "why can't we trade smaller when it's noisy and only since 2010"): "From: 2010. When it's noisy: smaller when noisy.",
    ("Trend", "do the opposite"): "Bet against the trend.",
    ("Levels", "hold for 10 days on gold"): "Hold for: 10 trading days. Markets: gold.",
    ("Levels", "only when 50% of the money switches"): "Money that has to switch: 50% or more.",
    ("Levels", "take profit at 3% and stop loss at 1%"): "Get out once it's up: 3%. Get out if it's down: 1%.",
    ("Levels", "without natural gas"): "Markets: all but natural gas.",
    ("Levels", "only when it's above its 200 day average"): "Only when it is above its 200-day average.",
    ("Auctions", "use 5-year bonds and buy after the auction"): "Market: US 5-year bonds. Buy on the day, sell 5 trading days after.",
    ("Auctions", "sell 3 days before and buy back a day after"): "Sell 3 trading days before, buy back 1 trading day after.",
    ("Auctions", "buy the day before and sell the day after"): "Buy 1 trading day before, sell 1 trading day after.",
    ("Auctions", "sell 5-year bonds 3 days before with no fees only when the vix is above 20"):
        "Trading costs: none. Market: US 5-year bonds. Sell 3 trading days before, buy back on the day. Only when the VIX is above 20.",
    ("Auctions", "skip it when there's a Fed meeting"): "Never when there's a Fed decision while it's on.",
    ("Auctions", "hold for 10 days but not when the VIX is above 30 and not in March"):
        "Sell 10 trading days before, buy back on the day. Never when the VIX is above 30, or in March.",
    ("Momentum", "ride it instead of betting against it"): "Follow it.",
    ("Momentum", "hold gold for 1 week when the score is above 70"): "Hold for: 5 trading days. Markets: gold. Score: 70 or more.",
    ("Momentum", "score below 30"): "Score: 30 or less.",
    ("Crowd", "get in earlier and sell after 2 weeks"): "Wait for: 5 trading days. Get off: two weeks.",
    ("Crowd", "only big tech companies"): "Companies: big only. Sectors: information technology.",
    ("Crowd", "get off if it slips 5%"): "Get off: price slips 5%.",
    ("Crowd", "skip it when stocks have fallen 5% in a month"): "Never when the S&P 500 has fallen 5% or more in 21 trading days."}


@pytest.mark.parametrize("idea,text", READS)
def test_reads_plain_words(idea, text):
    reading = adapt.read(idea, text)
    assert reading.version, reading.problems
    assert adapt.says(reading.version) == READS[idea, text]
    assert adapt.load(reading.version.key).key == reading.version.key and adapt.changed(reading.version)


@pytest.mark.parametrize("idea,text,hint", [
    ("Trend", "", "Type a change"), ("Trend", "bananas", "bananas"), ("Trend", "add a stop loss of 2%", "always in the market"), ("Trend", "hold for 10 days", "until the trend turns"),
    ("Levels", "since 2021", "sealed"), ("Momentum", "since 2016", "2015 onwards is sealed"), ("Crowd", "only since 2020", "sealed"),
    ("Auctions", "get out if it's down 2%", "in bp"), ("Auctions", "on 7 year bonds", "2, 5, 10 and 30"), ("Auctions", "do it on gilts but not over month end", "being saved"),
    ("Levels", "hold for 5 days", "already"), ("Levels", "hold for 5 years", "between"), ("Levels", "hold for 10 days on silver somehow with bitcoin 17", "17"),
    ("Trend", "__import__('os').system('ls')", "didn't follow")])
def test_says_what_it_cannot_do(idea, text, hint):
    reading = adapt.read(idea, text)
    assert reading.version is None and hint in " ".join(reading.problems)


def test_every_suggestion_reads():
    assert all(adapt.read(idea, x).version for idea, some in adapt.CHANGE.items() for x in some)


def test_every_number_and_market_is_used_or_owned_up_to():
    for idea, text in READS:
        assert adapt._unused(ask.tidy(text), adapt.read(idea, text).version) is None or adapt.read(idea, text).assumed
    assert adapt._unused(" hold for 10 days on gold ", adapt.Version("Levels", {"hold": 10})) == "gold"
    assert "10" in adapt._unused(" hold for 10 days on gold ", adapt.Version("Levels", {"markets": ("Gold",)}))


def test_ai_answers_are_checked_like_everything_else():
    good = {"changes": {"hold": 10, "only": [{"kind": "level", "market": "VIX", "way": "above", "size": 20, "already": True}]}}
    assert adapt.says(adapt.from_ai("Levels", good).version) == "Hold for: 10 trading days. Only when the VIX is above 20."
    for bad in ({}, {"changes": {}}, {"changes": {"hold": "x"}}, {"changes": {"hold": 9999}}, {"changes": {"hack": 1}}, {"changes": {"only": [{"kind": "exec"}]}}, [],
                {"changes": {"markets": ["Bitcoin"]}}, {"changes": {"last": 2025}}, {"changes": {"side": "x"}}):
        assert adapt.from_ai("Levels", bad).version is None


# ── Running them ───────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def data():
    """Real yields and rides, and made-up commodity prices."""
    days, rng = pd.bdate_range("2000-01-03", "2019-12-31"), np.random.default_rng(3)
    prices = {m: pd.Series(100 * np.exp(np.cumsum(rng.normal(0, .012, len(days)))), days) for m in momentum.MARKETS}
    weeks = pd.date_range("2000-01-04", "2019-12-31", freq="W-TUE")
    history = {m: (p, pd.Series(np.clip(np.cumsum(rng.normal(0, .02, len(weeks))), -.5, .5), weeks)) for m, p in prices.items()}
    news = feeds.news_dates()
    return {"gilts": feeds.gilt_history(), "sonia": feeds.sonia_history(), "treasuries": feeds.treasury_history(), "fed_funds": feeds.fed_funds(),
            "auctions": {b: feeds.us_auctions(b) for b in lab.BOND_YEARS}, "gilt_auctions": feeds.gilt_auctions(), "rides": feeds.crowd_rides(), "news": news,
            "commodities": prices, "history": history, "mix": lab.mix_of_funds(feeds.fund_positions()), "months": lab.scored_months(history, news)}


@pytest.fixture(scope="module")
def dates():
    return ask.events_from(feeds.news_dates(), {b: feeds.us_auctions(b) for b in lab.BOND_YEARS})


SAME = {"Trend": {"lookback": 100, "way": "Trade normally"}, "Levels": {"share": .3, "ahead": 5, "side": lab.WITH_FUNDS}, "Auctions": {"bond": "10Y", "side": lab.BUY, "days": 5},
        "Momentum": {"side": lab.AGAINST, "score": 60, "size": .5, "part": "All three"}, "Crowd": {"window": 21, "climb": 1.0, "crowd": 2.0, "way": crowd.IN_OUT, "size": lab.BOTH}}


@pytest.mark.parametrize("idea", SAME)
def test_the_original_is_exactly_what_the_page_tested(idea, data, dates):
    mine, theirs = adapt_run.run(adapt.Version(idea), data, {}, dates), lab.run(idea, data, SAME[idea])
    assert len(mine.trades) == len(theirs.trades)
    np.testing.assert_allclose(np.sort(lab.net(mine.trades)), np.sort(lab.net(theirs.trades)), atol=1e-4)


def test_changed_versions_match_the_lab_too(data, dates):
    for idea, change, settings in (("Auctions", {"market": "US 5-year bonds", "enter": 0, "leave": 5, "side": "buy"}, {"bond": "5Y", "side": lab.SELL, "days": 5}),
                                   ("Levels", {"hold": 10}, {"share": .3, "ahead": 10, "side": lab.WITH_FUNDS}),
                                   ("Momentum", {"score": 70, "side": lab.FOLLOW}, SAME["Momentum"] | {"score": 70, "side": lab.FOLLOW}),
                                   ("Trend", {"lookback": 50}, SAME["Trend"] | {"lookback": 50}), ("Crowd", {"window": 5}, SAME["Crowd"] | {"window": 5})):
        mine, theirs = adapt_run.run(adapt.Version(idea, change), data, {}, dates), lab.run(idea, data, settings)
        np.testing.assert_allclose(np.sort(lab.net(mine.trades)), np.sort(lab.net(theirs.trades)), atol=1e-4)


def test_stops_act_at_the_next_close():
    paths = np.array([[-1.0, -3.0, -2.5, 4.0], [1.0, 2.0, 6.0, 5.0], [0.5, 0.2, 0.1, 0.3], [-3.0, -1.0, np.nan, np.nan]])
    made, out, done = adapt_run.settle(paths, np.full(4, 4), stop=2, target=5)
    assert made.tolist() == [-2.5, 5.0, 0.3, -1.0] and out.tolist() == [3, 4, 4, 2] and done.tolist() == [True, True, True, True]
    made, out, done = adapt_run.settle(paths, np.full(4, 4), 0, 0)
    assert made.tolist() == [4.0, 5.0, 0.3, -1.0] and done.tolist() == [True, True, True, False]


def test_conditions_only_know_the_evening_before():
    days = pd.bdate_range("2019-01-01", periods=30)
    vix = pd.Series(15.0, days)
    vix.iloc[10:] = 40
    w = ask.When("level", "VIX", "above", 25.0, already=True)
    hit = adapt_run.holds(w, days, days, {"VIX": vix}, {}, days)
    assert not hit[10] and hit[11]


def test_a_fed_meeting_counts_only_while_the_trade_is_on(dates):
    days = feeds.treasury_history().index
    fed = pd.Timestamp("2018-06-13")
    at = days.get_loc(fed)
    start, w = days[[at - 5, at - 1, at, at + 1]], ask.When("event", event="a Fed decision")
    assert adapt_run.holds(w, start, days[[at - 1, at, at + 4, at + 5]], {}, dates, days).tolist() == [False, True, False, False]


def test_filters_only_ever_remove_trades(data, dates):
    vix = {"VIX": pd.Series(np.random.default_rng(1).uniform(10, 40, 6000), pd.bdate_range("2000-01-03", periods=6000))}
    for idea in ("Levels", "Auctions", "Momentum", "Crowd"):
        every = adapt_run.run(adapt.Version(idea), data, vix, dates).trades
        parts = [adapt_run.run(adapt.read(idea, f"{x} when the vix is above 25").version, data, vix, dates).trades for x in ("only", "skip it")]
        assert len(every) == sum(map(len, parts)) and all(len(p) for p in parts)
        assert lab.net(every).sum() == pytest.approx(sum(lab.net(p).sum() for p in parts), abs=1e-3)


def test_sealed_years_never_move_the_answer(data, dates):
    later = {m: p.where(p.index <= momentum.BUILD_END, p * 3) for m, p in data["commodities"].items()}
    changed = data | {"commodities": later}
    v = adapt.Version("Momentum", {"hold": 10})
    pd.testing.assert_frame_equal(adapt_run.run(v, data, {}, dates).trades, adapt_run.run(v, changed, {}, dates).trades)
    longer = pd.bdate_range("2000-01-03", "2024-12-31")
    gold = pd.Series(np.exp(np.cumsum(np.random.default_rng(2).normal(0, .01, len(longer)))), longer)
    r = adapt_run.run(adapt.Version("Trend", {"market": "gold"}), data, {"gold": gold}, dates)
    assert r.trades.index[-1] <= ask.SEALED and "hold" in r.trades.attrs


def test_noise_is_never_called_good(data, dates):
    good = 0
    for text in ("hold for 10 days", "only gold and silver", "bet against the funds", "get out if it's down 2%", "only buy", "since 2010"):
        v = adapt.read("Levels", text).version
        c = adapt_run.compare(v, data, {}, dates)
        new, old = lab.judge(c["new"], 54), lab.judge(c["old"], 53)
        verdict, mood, reasons = adapt_run.why(v, c, new, old)
        assert verdict and len(reasons) <= 3
        good += mood == "up"
    assert good == 0


def test_the_gap_is_judged_side_by_side(data, dates):
    old = adapt_run.run(adapt.Version("Levels"), data, {}, dates)
    better = lab.Result(old.trades.assign(gross=old.trades["gross"] + 0.5), old.random)
    assert adapt_run.gap(better, old, 1.0)["size"] == pytest.approx(0.5) and adapt_run.gap(better, old, 1.0)["luck"] < 0.01
    assert adapt_run.gap(old, old, 1.0)["luck"] == 0.5


# ── Going forward ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("idea,change", [("Levels", {"hold": 10}), ("Auctions", {"enter": -3}), ("Auctions", {"enter": 0, "leave": 5, "side": "buy", "market": "US 5-year bonds"}),
                                         ("Momentum", {"hold": 10}), ("Momentum", {})])
def test_following_gives_the_same_trades_as_the_backtest(idea, change, data, dates):
    """Pretend a version was made in 2012, and follow it with everything up to a later day."""
    since, until = pd.Timestamp("2012-06-01"), pd.Timestamp("2014-10-15")
    cut = lambda x: x[x.index <= until]
    seen = data | {"commodities": {m: cut(p) for m, p in data["commodities"].items()}, "history": {m: (cut(p), cut(h)) for m, (p, h) in data["history"].items()},
                   "treasuries": cut(data["treasuries"])}
    v = adapt.Version(idea, change)
    t = adapt_run.run(v, seen, {}, dates, since).trades
    past = adapt_run.run(v, data, {}, dates).trades
    assert len(t) > 5 and (t["start"] > since).all()
    done = lambda x: set(zip(x["start"], x["end"], x["gross"].round(6)))
    closed = t[~t["open"].astype(bool)]
    early = until - pd.Timedelta(days=10)                                  # the newest ones may be a day either side of closing
    assert done(closed) <= done(past) and done(past[(past["start"] > since) & (past["end"] <= early)]) <= done(closed)


def test_nothing_counts_before_a_version_was_made(data, dates):
    last = data["treasuries"].index[-1]
    for idea in ("Levels", "Auctions", "Momentum", "Trend"):
        r = adapt_run.follow(adapt.Version(idea), data, {}, dates, last + pd.Timedelta(days=1))
        assert r["yours"]["closed"] + r["yours"]["open"] == 0 and r["yours"]["profit"] == 0


def crowd_lines(days=20, found_on=3):
    index = pd.bdate_range("2027-01-04", periods=days)
    return [{"day": str(d.date()), "moves": {"AAA": 1.0, "BBB": 0.0}, "crowd": {"AAA": 3.0, "BBB": 1.0}, "similar": {"Energy": 0.0},
             "found": [{"ticker": "AAA", "sector": "Energy", "size": "big", "fits": [[5, 1.0, 3.0]]}] if k in (found_on, found_on + 1) else []} for k, d in enumerate(index)]


def test_live_crowds_follow_each_setting(data, dates):
    seen = data | {"crowd_days": crowd_lines()}
    v = adapt.Version("Crowd", {"window": 5, "crowd": 3.0, "way": "Sell after 5 days"})
    r = adapt_run.follow(v, seen, {}, dates, pd.Timestamp("2027-01-01"))
    assert r["yours"]["closed"] == 1 and r["yours"]["profit"] == pytest.approx((1.01 ** 5 - 1) * 100 - 0.2)          # one ride, though it fired twice
    assert r["original"]["closed"] + r["original"]["open"] == 0                                                     # it didn't fit the original's settings
    still = adapt.Version("Crowd", {"window": 5, "crowd": 3.0, "way": crowd.NEVER})
    assert adapt_run.follow(still, seen, {}, dates, pd.Timestamp("2027-01-01"))["yours"]["open"] == 1
    assert adapt_run.follow(v, seen, {}, dates, pd.Timestamp("2027-01-07"))["yours"]["closed"] == 0                 # found before it was made


def test_the_daily_log_reads_back(tmp_path):
    path = tmp_path / "days.jsonl"
    rows = [{"shares": ["AAA", "BBB"], "sectors": ["Energy", "Materials"], "sizes": ["big", "smaller"]},
            {"day": "2026-12-23", "moves": [123, -50], "crowd": [31, 9], "similar": {"Energy": 10}, "found": [[1, [[5, 1.0, 3.0]]]]}]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    day = feeds.crowd_days(path)[0]
    assert day["moves"] == {"AAA": 1.23, "BBB": -0.5} and day["crowd"]["AAA"] == 3.1 and day["found"][0] == {"ticker": "BBB", "sector": "Materials", "size": "smaller", "fits": [[5, 1.0, 3.0]]}


def test_the_daily_job_only_ever_adds_new_days(tmp_path, monkeypatch):
    from scripts import update_crowd
    days, names, rng = pd.bdate_range("2026-01-05", periods=150), ["AAA", "BBB", "CCC"], np.random.default_rng(1)
    table = lambda x: pd.DataFrame(x, days, names)
    close = table(100 * np.exp(np.cumsum(rng.normal(0, .01, (150, 3)), axis=0)))
    vol = table(np.full((150, 3), 100.0))
    off = table(np.full((150, 3), 40.0))
    close.iloc[-3:, 0] *= [1.1, 1.2, 1.3]
    off.iloc[-3:, 0] = 90
    data = {"close": close, "vol": vol, "off": off, "filed": table(False), "allowed": table(True), "size": table("big"), "sector": pd.Series("Energy", names)}
    path = tmp_path / "days.jsonl"
    cut = {k: v.iloc[:-1] if isinstance(v, pd.DataFrame) else v for k, v in data.items()}
    update_crowd.record(cut, names, path)
    first = path.read_text()
    update_crowd.record(data, names, path)
    assert path.read_text().startswith(first) and len(feeds.crowd_days(path)) == update_crowd.LOOK_BACK + 1
    update_crowd.record(data, names, path)
    assert len(feeds.crowd_days(path)) == update_crowd.LOOK_BACK + 1
    newest = feeds.crowd_days(path)[-1]
    assert [f["ticker"] for f in newest["found"]] == ["AAA"] and [1, 0.0, 1.5] in newest["found"][0]["fits"]
    assert newest["moves"]["AAA"] == pytest.approx((close["AAA"].iloc[-1] / close["AAA"].iloc[-2] - 1) * 100, abs=0.01)


def test_typed_ideas_can_be_followed():
    days = pd.bdate_range("2026-12-01", periods=30)
    gold = pd.Series(100.0 + np.arange(30), days)
    rule = ask.read("buy gold on Mondays, hold 2 days").rule
    t = ask.follow(rule, {"gold": gold}, {}, pd.Timestamp("2026-12-24"))
    assert (t["start"] > "2026-12-24").all() and (t["start"].dt.day_of_week == 0).all() and t["gross"].iloc[0] > 0
    from dataclasses import asdict
    assert ask.load(json.loads(json.dumps(asdict(rule)))) == rule
