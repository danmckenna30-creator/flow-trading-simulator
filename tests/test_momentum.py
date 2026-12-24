"""The momentum score: the right news days, no peeking, and a test that finds chasing only when it's there."""
import numpy as np
import pandas as pd
import pytest

from algo_lab import momentum as m
from algo_lab.periods import Locked
from terminal import feeds

DAYS = pd.bdate_range("2000-08-01", "2014-12-31")
NONE = pd.DataFrame({"date": pd.to_datetime([]), "news": []})


def market(seed, days=DAYS):
    rng = np.random.default_rng(seed)
    price = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.012, len(days)))), days)
    weeks = pd.date_range("1999-06-01", days[-1], freq="W-TUE")
    held = pd.Series(np.clip(np.cumsum(rng.normal(0, 0.03, len(weeks))) * 0.3, -0.6, 0.6), weeks)
    return price, held


def test_scheduled_news_lands_on_the_right_days():
    days = pd.bdate_range("2024-01-01", "2024-02-29").drop([pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-15")])     # holidays
    dates = pd.DataFrame({"date": pd.to_datetime(["2024-01-31", "2024-01-15"]), "news": ["Fed", "Jobs"]})
    hit = lambda name: [str(d.date()) for d in days[m.news_days(days, name, dates)]]
    assert hit("Gold") == ["2024-01-16", "2024-01-31", "2024-02-01"]                    # the holiday moves on, and the Fed gets two days
    oil, gas = hit("WTI crude"), hit("Natural gas")
    assert "2024-01-18" in oil and "2024-01-17" not in oil and "2024-01-24" in oil      # Thursday after a Monday holiday
    assert "2024-01-11" in gas and "2024-01-10" not in gas


def test_a_sudden_jump_counts_as_news():
    r = pd.Series(np.random.default_rng(0).normal(0, 0.01, 200))
    r.iloc[150] = 0.08
    assert m.jumps(r)[150] and m.jumps(r).mean() < 0.12


def test_quiet_part_tells_news_from_drift():
    days = pd.bdate_range("2024-01-01", periods=140)
    small = np.random.default_rng(1).normal(0, 0.004, 140)
    drift, news = small.copy(), small.copy()
    drift[-21:] = 0.006
    news[-21:], news[-10] = 0.0, 0.126
    q = [m.price_parts(pd.Series(100 * np.exp(np.cumsum(x)), days), "Gold", NONE)["quiet"].iloc[-1] for x in (drift, news)]
    assert q[0] > 0.95 and q[1] < 0.05


def test_funds_buying_on_their_own_first_lowers_the_score():
    price, held = market(2)
    start, base = price.index[-22], m.parts(price, held, "Gold", NONE).iloc[-1]
    early = held.copy()
    early[(early.index > start - pd.Timedelta(days=27)) & (early.index <= start)] += 0.2 * base["side"]
    assert m.parts(price, early, "Gold", NONE).iloc[-1]["nobody"] < base["nobody"] - 0.1


def test_reports_are_only_used_once_they_are_out():
    price, held = market(3)
    changed = held.copy()
    changed[changed.index > price.index[-1] - pd.Timedelta(days=m.OUT_AFTER)] += 5       # not published yet
    a, b = (m.parts(price, h, "Gold", NONE).iloc[-1] for h in (held, changed))
    pd.testing.assert_series_equal(a, b)


def test_scores_never_use_the_future():
    price, held = market(4)
    cut = 3000
    whole = m.months(price, held, "Gold", NONE)
    part = m.months(price.iloc[:cut], held[held.index <= price.index[cut - 1]], "Gold", NONE)
    columns = ["side", "size", "quiet", "nobody", "crowded", "score"]
    pd.testing.assert_frame_equal(whole.loc[part.index[:-1], columns], part[columns].iloc[:-1])
    assert part["score"].notna().sum() > 80 and part["score"].dropna().between(0, 100).all()


def world(seed, pull=0.0):
    """Eight markets. With pull above 0, big chasing moves fall back the next month."""
    tables = []
    for k in range(8):
        t = m.months(*market(100 * seed + k), "Gold", NONE).assign(market=f"M{k}")
        chasing = (t["score"] >= m.CHASING) & (t["size"] >= m.BIG)
        tables.append(t.assign(next=t["next"] - pull * t["side"] * t["normal"] * chasing))
    return pd.concat(tables).sort_index()


def test_finds_chasing_when_it_is_there():
    found, plain = m.run(world(1, 0.5), "build", sets=200), m.run(world(1), "build", sets=200)
    assert m.passed(found) and found["profit"] == pytest.approx(plain["profit"] + 0.5)
    assert found["bets"] > 100


def test_rarely_passes_on_noise():
    assert np.mean([m.passed(m.run(world(s), "build", sets=200)) for s in range(12)]) <= 0.17


def test_the_final_years_are_locked():
    t = world(1)
    with pytest.raises(Locked):
        m.stretch(t, "final")
    assert m.stretch(t, "build")["left"].max() <= m.BUILD_END


def test_news_dates_are_usable():
    t = feeds.news_dates()
    assert set(t["news"]) == {"Fed", "Inflation", "Jobs"} and not t.duplicated().any()
    jobs = t[t["news"] == "Jobs"]["date"]
    assert (jobs.dt.day_of_week == 4).mean() > 0.95 and t["date"].max() > pd.Timestamp("2027-06-01")


def test_todays_reading_matches_the_monthly_score():
    price, held = market(5, pd.bdate_range("2000-08-01", "2014-11-03"))          # one day into a new month
    monthly = m.months(price.iloc[:-1], held, "Gold", NONE)
    reading = m.now(price, held, "Gold", NONE)
    assert 0 <= reading["score"] <= 100 and reading["date"] == price.index[-1] and len(monthly) > 150
    assert reading["move"] == pytest.approx((price.iloc[-1] / price.iloc[-1 - m.MONTH] - 1) * 100)


def test_markets_match_the_levels_project():
    from scripts.update_positions import FRESH, MARKETS
    assert m.MARKETS == {**MARKETS, **FRESH}
