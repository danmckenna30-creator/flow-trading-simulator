import numpy as np
import pandas as pd
import pytest

from terminal import feeds, ideas, signals, ui


def prices(**cols):
    n = len(next(iter(cols.values())))
    return pd.DataFrame(cols, index=pd.bdate_range("2026-01-01", periods=n))


def test_headline_words_match_whole_words_only():
    assert signals.themes(["Minister said rain delayed the train to Ukraine"]) == {}
    assert "ai_hype" in signals.themes(["AI spending lifts chip stocks"])
    assert "inflation" not in signals.themes(["Federation confectionery sales"])
    assert signals.topic("Fed holds rates") == "policy"


def test_correlation_uses_returns_not_levels():
    rng = np.random.default_rng(0)
    # Two unrelated markets that both happen to trend up.
    a, b = (100 * np.cumprod(1 + 0.01 + rng.normal(0, 0.005, 200)) for _ in range(2))
    frame = prices(a=a, b=b)
    assert frame.corr().iloc[0, 1] > 0.9
    assert abs(signals.return_correlation(frame, 199).iloc[0, 1]) < 0.2


def test_snapshot_flags_missing_days_and_stale_prices():
    frame = prices(x=np.linspace(100, 110, 80))
    frame.iloc[-2, 0] = np.nan
    row = feeds.snapshot(frame, frame.index[-1]).loc["x"]
    assert row["days"] == 2 and not row["stale"]
    assert feeds.snapshot(frame, frame.index[-1] + pd.Timedelta(days=10)).loc["x", "stale"]


def test_risk_score_direction_and_missing_markets():
    snap = pd.DataFrame({"z": {"S&P 500": 2.0, "VIX": -2.0, "Copper": 1.0, "USD/JPY": 1.0, "Brent crude": 1.0}})
    score, parts = signals.risk_score(snap)
    assert score > 1 and signals.risk_label(score) == "Risk-on" and parts["VIX"] > 0
    only_spx, _ = signals.risk_score(snap.loc[["S&P 500"]])
    assert only_spx == pytest.approx(2.0)
    assert np.isnan(signals.risk_score(snap.iloc[:0])[0])


@pytest.mark.parametrize("two,ten,expected", [
    (0.10, 0.30, "Bear steepening"), (-0.30, -0.10, "Bull steepening"),
    (0.30, 0.10, "Bear flattening"), (-0.10, -0.30, "Bull flattening"), (0.1, 0.1, "Parallel move up of 10bp"), (0.01, 0.01, "Little change")])
def test_curve_moves_are_named_correctly(two, ten, expected):
    curve = pd.DataFrame({"2Y": np.linspace(4, 4 + two, 21), "10Y": np.linspace(4.5, 4.5 + ten, 21)})
    assert signals.curve_move(curve) == expected


def test_spreads_only_compare_the_same_day():
    days = pd.bdate_range("2026-12-01", periods=3)
    uk, us = pd.Series([5.0, 5.1], days[:2]), pd.Series([4.9, 4.9, 5.5], days)
    assert signals.spread_bp(uk, us).round(6).tolist() == [10.0, 20.0]


def test_curve_shape():
    assert [signals.curve_shape(s) for s in (-0.1, 0.1, 0.5, 1.5)] == ["Inverted", "Flat", "Normal", "Steep"]


def test_bank_of_england_download_is_retried(monkeypatch):
    import io
    import zipfile
    calls = []

    class Reply:
        content = b""
        def raise_for_status(self): pass

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError
        buffer = io.BytesIO()
        zipfile.ZipFile(buffer, "w").close()
        Reply.content = buffer.getvalue()
        return Reply()

    monkeypatch.setattr(feeds.requests, "get", flaky)
    monkeypatch.setattr(feeds.time, "sleep", lambda s: None)
    assert feeds.boe_latest() is not None and len(calls) == 3


def test_no_download_means_old_gilts_with_their_real_date():
    assert feeds.gilt_curve(None).index[-1] == feeds._stored("gilt_curve.csv").index[-1]
    assert feeds.sonia_forwards(None).empty


def test_stored_yield_history_is_clean():
    for name in ("gilt_curve.csv", "ust_curve.csv"):
        frame = feeds._stored(name)
        assert frame.index.is_monotonic_increasing and frame.index.is_unique and len(frame) > 5000
        assert frame.stack().dropna().between(-1, 10).all()


def idea(**kw):
    return {"direction": "BUY", "entry_price": 100, "target": 110, "stop": 95, "status": "Open",
            "date": "2026-01-01 10:00", "risk_reward": 2.0, "horizon": "1 Month", **kw}


def bars(rows):
    return pd.DataFrame(rows, columns=["High", "Low", "Close"], index=pd.bdate_range("2026-01-01", periods=len(rows)))


def test_a_stop_hit_between_visits_counts():
    # Dips to 94 on day two, then closes the week at 108.
    out = ideas.score(idea(), bars([(101, 99, 100), (101, 94, 100), (109, 100, 108)]))
    assert "Lost" in out["status"] and out["pnl_pct"] == -5.0 and out["closed"] == "2026-01-02"


def test_target_and_both_levels_in_one_day():
    assert "Won" in ideas.score(idea(), bars([(101, 99, 100), (111, 100, 109)]))["status"]
    assert "Lost" in ideas.score(idea(), bars([(101, 99, 100), (111, 94, 109)]))["status"]


def test_the_entry_day_range_is_ignored():
    assert ideas.score(idea(), bars([(115, 90, 101)]))["status"] == "Open"


def test_sell_ideas_score_the_right_way_round():
    out = ideas.score(idea(direction="SELL", target=90, stop=105), bars([(101, 99, 100), (100, 89, 91)]))
    assert "Won" in out["status"] and out["pnl_pct"] == 10.0


def test_backwards_levels_are_rejected():
    assert ideas.check_levels("BUY", 100, 95, 90)       # v1 accepted this and showed a positive risk/reward
    assert ideas.check_levels("SELL", 100, 110, 95)
    assert ideas.check_levels("BUY", 100, 110, 95) is None


def test_summary_reports_average_r():
    s = ideas.summary([idea(status="✅ Won"), idea(status="❌ Lost"), idea(status="❌ Lost"), idea()])
    assert s["hit_rate"] == pytest.approx(1 / 3) and s["average_r"] == pytest.approx(0) and s["open"] == 1


def test_swap_curve_falls_back_to_stored_history():
    curve = feeds.swap_curve(None)
    assert list(curve.columns) == feeds.SWAP_TENORS and len(curve) > 2000 and curve.index.is_monotonic_increasing


def test_sonia_chart_keeps_todays_rate_off_the_edge_and_dates_its_prices(monkeypatch):
    drawn = []
    monkeypatch.setattr(ui, "chart", lambda fig, *a, **k: drawn.append(fig))
    today = pd.Timestamp.today().normalize()
    forwards = pd.DataFrame([[4.16, 4.94, 4.60], [4.01, 4.64, 4.41]], columns=[1, 12, 60],
                            index=[today - pd.offsets.BDay(12), today - pd.offsets.BDay(9)])
    ui.sonia_forwards(forwards, pd.Series([3.98]), 230, key="x")
    low, high = drawn[0].layout.yaxis.range
    assert low <= 3.98 - 0.5 and high >= 4.94 + 0.5
    assert "working days old" in ui.sonia_forwards_note(forwards)
    fresh = forwards.set_axis([today - pd.offsets.BDay(3), today - pd.offsets.BDay(1)])
    assert "old" not in ui.sonia_forwards_note(fresh)
