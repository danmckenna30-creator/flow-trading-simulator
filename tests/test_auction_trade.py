"""The same-week check, the costs and the live tracker."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import auction_trade as trade
from algo_lab import auctions
from terminal import feeds

DAYS = pd.bdate_range("1979-06-01", "2008-12-31")
MONTHS = DAYS.to_period("M")
TENTH = pd.DatetimeIndex([DAYS[MONTHS == m][7] for m in MONTHS.unique()])        # the same trading day every month
SOLD = TENTH[TENTH.month.isin([2, 5, 8, 11])]


def walk(seed, on=(), bump=0.0):
    y = pd.Series(8 + np.cumsum(np.random.default_rng(seed).normal(0, 0.05, len(DAYS))), DAYS)
    for s in DAYS.get_indexer(on):
        if 5 <= s < len(DAYS) - 5:
            y.iloc[s - 4: s + 5] += bump / 100 * (1 - np.abs(np.arange(-4, 5)) / 5)
    return y


def test_tells_an_auction_effect_from_a_week_of_the_month():
    assert auctions.same_week(walk(1, SOLD, 12), SOLD)["verdict"] == auctions.AUCTION
    assert auctions.same_week(walk(1, TENTH, 12), SOLD)["verdict"] == auctions.WEEK


def test_rarely_blames_the_auction_for_noise():
    found = [auctions.same_week(walk(s), SOLD, runs=1000)["verdict"] == auctions.AUCTION for s in range(40)]
    assert np.mean(found) <= 0.15


def test_stand_ins_match_the_auctions_place_in_the_month():
    picked = auctions.stand_ins(DAYS, SOLD, "1980-01", "2008-12")
    assert set(picked) == set(TENTH[(TENTH >= "1980-01-01") & ~TENTH.isin(SOLD)])


def curve(moves, start="2026-12-28"):
    y = 4 + np.cumsum(np.r_[0, moves]) / 100
    days = pd.date_range(start, periods=len(y), freq=trade.TRADING_DAY)
    return pd.DataFrame({"5Y": y, "10Y": y}, days)


FUNDS = pd.Series(4.0, pd.date_range("2026-12-01", "2027-06-30"))


def test_shorting_makes_money_when_yields_rise():
    up, down = (trade.results(curve([m] * 5), FUNDS, 0, 5).iloc[0] for m in (2, -2))
    assert up["move"] == pytest.approx(10, abs=0.2) and down["move"] == pytest.approx(-10, abs=0.2)
    assert up["net"] == pytest.approx(up["move"] + up["carry"] + up["cost"])
    assert up["dollars"] == pytest.approx(up["net"] * 8100, rel=0.03)       # a bp on $10m of 10-years is about $8,000


def test_doing_nothing_useful_costs_money():
    flat = trade.results(curve([0] * 5), FUNDS - 1, 0, 5).iloc[0]           # yields still, bond pays 1% more than cash
    assert flat["move"] == pytest.approx(0) and flat["cost"] == -0.6
    assert flat["carry"] == pytest.approx(-1.0 * 8 / 365 / 0.0817, rel=0.02)     # 8 days, with New Year's Day off


def test_every_day_agrees_with_one_trade():
    c = curve(np.random.default_rng(0).normal(0, 5, 40))
    table = trade.every_day(c, FUNDS)
    one = trade.results(c, FUNDS, 10, 15).iloc[0]
    assert table.loc[c.index[15], "net"] == pytest.approx(one["net"]) and len(table) == 36


def test_live_trade_waits_opens_and_closes():
    auction, whole = pd.Timestamp("2027-01-12"), curve([1] * 20)
    calendar = [pd.Timestamp("2026-12-08"), auction]
    assert trade.sell_day(auction) == pd.Timestamp("2027-01-05")
    seen = {}
    for last in ("2027-01-04", "2027-01-05", "2027-01-08", "2027-01-12"):
        row = trade.live(whole[:last], FUNDS, calendar)
        assert len(row) == 1                                                # December's was before the freeze
        seen[last] = row.iloc[0]
    assert [r["status"] for r in seen.values()] == ["Waiting", "Open", "Open", "Closed"]
    assert seen["2027-01-05"]["net"] == pytest.approx(-0.3)                 # only the cost of getting in
    assert seen["2027-01-08"]["move"] == pytest.approx(3, abs=0.1) and seen["2027-01-12"]["move"] == pytest.approx(5, abs=0.1)


def test_sell_day_skips_holidays():
    assert trade.sell_day(pd.Timestamp("2027-02-18")) == pd.Timestamp("2027-02-10")      # Presidents' Day is the 15th


def test_the_live_rule_has_not_changed():
    """If this fails, someone has changed the rule while it was being tracked. Don't."""
    assert (trade.FROZEN, trade.HOLD, trade.COST_BP, trade.SIZE) == (pd.Timestamp("2026-12-24"), 5, 0.3, 10_000_000)


CALENDAR = """<A><StartDate>2027-02-03</StartDate><EndDate>2027-08-01</EndDate>{}</A>"""
ROW = ("<AuctionCalendarDate><SecurityTermWeekYear>{}</SecurityTermWeekYear><TIPS>{}</TIPS><AuctionDate>{}</AuctionDate>"
       "</AuctionCalendarDate>")


def test_a_new_calendar_keeps_older_dates(monkeypatch, tmp_path):
    pd.DataFrame({"date": ["2027-01-12", "2027-02-10", "2027-03-10"]}).to_csv(tmp_path / "us_auction_calendar.csv", index=False)
    rows = [("4-Week", "", "2027-02-10"), ("10-Year", "N", "2027-02-11"), ("10-Year", "Y", "2027-03-18"), ("3-Year", "N", "2027-02-09"), ("10-Year", "N", "2027-05-12")]

    class Reply:
        content = CALENDAR.format("".join(ROW.format(*r) for r in rows)).encode()

        def raise_for_status(self):
            pass

    monkeypatch.setattr(feeds, "DATA", tmp_path)
    monkeypatch.setattr(feeds.requests, "get", lambda *a, **k: Reply())
    assert [str(d.date()) for d in feeds.auction_calendar()["date"]] == ["2027-01-12", "2027-02-11", "2027-05-12"]

    def down(*a, **k):
        raise ConnectionError

    monkeypatch.setattr(feeds.requests, "get", down)
    assert len(feeds.auction_calendar()) == 3
