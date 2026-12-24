"""Typing an idea: it has to be read correctly, admit what it can't follow, and be tested without peeking."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import ask, lab
from terminal import feeds

READS = {
    "Buy gold when the dollar falls 2% in a week, hold for a month": "Buy gold at the next close when the dollar has fallen 2% or more in 5 trading days. Hold for 21 trading days.",
    "if oil drops ten percent in a month buy it and hold 2 weeks": "Buy oil at the next close when oil has fallen 10% or more in 21 trading days. Hold for 10 trading days.",
    "sell the s&p after 5 up days in a row, hold 3 days": "Sell the S&P 500 at the next close when the S&P 500 has risen 5 days in a row. Hold for 3 trading days.",
    "Buy 10 year gilts when yields rise 20bp in a week. Hold for 10 days": "Buy UK 10-year bonds at the next close when the yield on UK 10-year bonds has risen 20bp or more in 5 trading days. Hold for 10 trading days.",
    "buy copper when it hits a six month high and the dollar is down 1% over the past week, keep for three weeks":
        "Buy copper at the next close when copper hits its highest close in 126 trading days, and the dollar has fallen 1% or more in 5 trading days. Hold for 15 trading days.",
    "Buy US 5-year bonds after an auction, hold 5 days": "Buy US 5-year bonds at the close on the day of a US 5-year auction. Hold for 5 trading days.",
    "sell US 30 year 5 days before the auction hold 5 days": "Sell US 30-year bonds at the close 5 trading days before a US 30-year auction. Hold for 5 trading days.",
    "buy stocks at the end of the month, sell after 4 days": "Buy the S&P 500 at the close on the last trading day of the month. Hold for 4 trading days.",
    "when the vix goes above 30 buy tech and hold for a quarter": "Buy the Nasdaq at the next close when the VIX goes above 30. Hold for 63 trading days.",
    "buy gold when it falls 3% in a week while it is above its 200 day average, hold a week":
        "Buy gold at the next close when gold has fallen 3% or more in 5 trading days, and gold is above its 200-day average. Hold for 5 trading days.",
    "short natural gas in January for a month": "Sell natural gas at the close on the first trading day of January. Hold for 21 trading days.",
    "buy oil when it falls 5% in a week and it's a Friday, hold 2 days":
        "Buy oil at the next close when oil has fallen 5% or more in 5 trading days, but only on a Friday. Hold for 2 trading days.",
    "buy the pound two days before the jobs report, hold 1 day": "Buy the pound at the close 2 trading days before a US jobs report. Hold for 1 trading day."}


@pytest.mark.parametrize("text", READS)
def test_reads_plain_words(text):
    reading = ask.read(text)
    assert reading.rule and reading.rule.says() == READS[text]


@pytest.mark.parametrize("text,hint", [
    ("", "Type an idea"), ("gold is shiny", "buy or sell"), ("buy bitcoin when it drops 10%", "bitcoin"), ("buy gold", "when to trade"),
    ("buy gold when it rains", "when it rains"), ("buy oil when gold rises", "How far does gold"), ("buy the vix when stocks fall 5% in a week", "can't trade the VIX"),
    ("buy gold when it falls 5% in a week and the moon is full", "moon"), ("buy uk 10 year bonds at month end", "being saved"),
    ("__import__('os').system('ls')", "buy or sell")])
def test_says_what_it_cannot_follow(text, hint):
    reading = ask.read(text)
    assert reading.rule is None and hint in " ".join(reading.problems)


def test_examples_all_read():
    assert all(ask.read(e).rule for e in ask.EXAMPLES)


def test_default_hold_is_owned_up_to():
    reading = ask.read("buy gold when it falls 5% in a week")
    assert reading.rule.hold == 5 and "didn't say how long" in reading.assumed[0]


def test_ai_answers_are_checked_like_everything_else():
    good = {"side": "buy", "market": "gold", "hold": 5, "when": [{"kind": "move", "market": "oil", "way": "down", "size": 5, "days": 5}]}
    assert ask.from_ai(good).rule.says().startswith("Buy gold at the next close when oil has fallen 5%")
    for bad in ({}, {"when": []}, good | {"market": "bitcoin"}, good | {"hold": 9999}, good | {"side": "hack"}, good | {"when": [{"kind": "exec", "market": "oil"}]},
                good | {"when": [{"kind": "event", "event": "a full moon"}]}, good | {"when": [{"kind": "move", "market": "oil", "way": "sideways", "size": 5}]}, []):
        assert ask.from_ai(bad).rule is None


DAYS = pd.bdate_range("2000-01-03", "2023-12-29")


def world(seed=0):
    rng = np.random.default_rng(seed)
    return {m.name: pd.Series((4 if m.bond else 100) * np.exp(np.cumsum(rng.normal(0, .01, len(DAYS)))), DAYS) for m in ask.MARKETS}


def test_trades_get_in_at_the_next_close_and_do_not_overlap():
    series = world()
    x = pd.Series(100.0, DAYS)
    x.iloc[100:103] = [94, 93, 92]
    x.iloc[103:] = 95
    series["gold"] = x
    r = ask.backtest(ask.read("buy gold when it falls 5% in a day, hold 3 days").rule, series, {})
    assert list(r.trades.index) == [DAYS[101]] and r.trades["gross"].iloc[0] == pytest.approx((95 / 93 - 1) * 100)


def test_bonds_gain_when_yields_fall():
    series = world()
    series["US 10-year bonds"] = pd.Series(np.linspace(6, 2, len(DAYS)), DAYS)
    buy, sell = (ask.backtest(ask.read(f"{side} us 10 year bonds on mondays, hold 5 days").rule, series, {}).trades["gross"].mean() for side in ("buy", "sell"))
    assert buy > 0 and sell == pytest.approx(-buy)


def test_sealed_years_stay_out_until_asked_for():
    series, dates = world(), ask.events_from(feeds.news_dates(), {})
    rule = ask.read("buy gold at month end, hold 2 days").rule
    seen, later = ask.backtest(rule, series, dates).trades.index, ask.backtest(rule, series, dates, sealed=True).trades.index
    assert seen.max() <= ask.SEALED < later.min()
    changed = {k: v.where(v.index <= ask.SEALED, v * 5) for k, v in series.items()}
    pd.testing.assert_frame_equal(ask.backtest(rule, series, dates).trades, ask.backtest(rule, changed, dates).trades)


def test_triggers_never_use_the_future():
    series = world(2)
    cut = {k: v.iloc[:3000] for k, v in series.items()}
    for text in ("falls 3% in a week", "makes a rise more than 2 times normal", "falls 3 days in a row", "hits a 50 day high", "crosses above its 50 day average", "goes above 100"):
        w = ask.read(f"buy gold when it {text}").rule.when[0]
        whole, part = ask.fired(w, DAYS, series, {}), ask.fired(w, DAYS[:3000], cut, {})
        assert (whole[:3000] == part).all() and part.any(), text


def test_nobody_can_trade_before_an_emergency_meeting():
    dates = ask.events_from(feeds.news_dates(), {})
    before, on = (ask.fired(ask.read(f"buy gold {w} a fed meeting").rule.when[0], DAYS, {}, dates) for w in ("the day before", "on the day of"))
    surprise = DAYS.get_loc(pd.Timestamp("2001-01-03"))                          # an emergency cut
    assert on[surprise] and not before[surprise - 1]
    planned = DAYS.get_loc(pd.Timestamp("2001-01-31"))
    assert on[planned] and before[planned - 1]


def test_auctions_do_not_get_a_go_at_years_already_seen():
    assert ask.seen_before(ask.read("buy us 5 year bonds after an auction").rule) and not ask.seen_before(ask.read("buy gold at month end").rule)


def test_noise_rarely_clears_the_bar():
    clear = 0
    for seed in range(15):
        r = ask.backtest(ask.read("buy gold when it falls 2% in a week, hold 5 days").rule, world(seed + 10), {})
        clear += lab.passed(lab.checks(lab.judge(r, 1), "%"))
    assert clear <= 2
