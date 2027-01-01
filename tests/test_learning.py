"""The lessons, the sums in them, and how it decides what to ask you."""
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from algo_lab import paper
from terminal import bigdays, drills, learn_box, learning, lessons, live, quant as Q, releases, store, test_box, ui

ROOT = Path(__file__).resolve().parents[1]
DAY = pd.Timestamp("2027-01-04")
later = lambda n: DAY + pd.Timedelta(days=n)
lesson = pytest.mark.parametrize("x", lessons.LESSONS, ids=lambda x: x.slug)


# ── The sums ──

def test_bets():
    assert Q.expected(.5, 1) == 0 and Q.expected(.4, 2, .1) == pytest.approx(.1) and Q.expected(Q.break_even(1.5, .05), 1.5, .05) == pytest.approx(0)
    assert Q.updated(.01, .9, .1) == pytest.approx(9 / 108)
    sizes = np.linspace(0, .9, 9001)
    assert sizes[np.argmax(Q.growth(sizes, .55, 2))] == pytest.approx(Q.kelly(.55, 2), abs=2e-4) and Q.kelly(.3, 1) == 0                # the formula really is the best size
    low, high = Q.likely_range(.5, 100)
    assert low == pytest.approx(.4038, abs=1e-3) and high == pytest.approx(.5962, abs=1e-3)                                            # the published Wilson range for 50 of 100


def test_bonds_against_repricing():
    for years, rate in ((2, .045), (10, .05), (30, .02)):
        assert Q.price(rate, rate, years) == pytest.approx(100)
        bumped = (Q.price(rate, rate - 1e-4, years) - Q.price(rate, rate + 1e-4, years)) / 2
        assert Q.dv01(100, rate, years) == pytest.approx(bumped, rel=1e-4)                                                              # the formula matches moving the yield and pricing it again
    f = Q.forward(.045, 2, .0465, 5)
    assert 1.045 ** 2 * (1 + f) ** 3 == pytest.approx(1.0465 ** 5)


def test_options_against_known_values_and_bumps():
    c = Q.call(100, 100, .2, 1)
    assert c["price"] == pytest.approx(7.9656, abs=1e-4) and Q.put(100, 100, .2, 1) == pytest.approx(c["price"])
    up, down = Q.call(100.01, 100, .2, 1)["price"], Q.call(99.99, 100, .2, 1)["price"]
    assert c["delta"] == pytest.approx((up - down) / .02, abs=1e-5) and c["gamma"] == pytest.approx((up - 2 * c["price"] + down) / 1e-4, abs=1e-4)
    assert c["theta"] == pytest.approx(Q.call(100, 100, .2, 1 - 1 / 365)["price"] - c["price"], rel=.01) and Q.call(105, 100, .2, 0)["price"] == 5


def test_luck_and_noise():
    draws = np.random.default_rng(1).normal(size=(20_000, 50)).max(axis=1).mean()
    assert Q.best_of(50) == pytest.approx(draws, abs=.02) and Q.best_of(1) == pytest.approx(0, abs=1e-6)
    x = np.arange(10.0)
    assert Q.smoothed(x, 3)[-1] == 8 and Q.smoothed(x, 3)[0] == 0


# ── The lessons ──

def test_the_list_hangs_together():
    assert len(lessons.LESSONS) == 16 == len(lessons.BY_SLUG) and set(Counter(x.topic for x in lessons.LESSONS).values()) == {4}
    seen = set()
    for x in lessons.LESSONS:
        assert set(x.needs) <= seen, x.slug                                                                                            # nothing needs a later lesson
        seen.add(x.slug)
        assert (ROOT / x.use.page).exists() and len(x.questions) == 3


@lesson
def test_every_picture_works_all_over_its_sliders(x):
    rng = np.random.default_rng(0)
    tries = [{s.key: s.start for s in x.sliders}, {s.key: s.low for s in x.sliders}, {s.key: s.high for s in x.sliders}]
    tries += [{s.key: s.low + s.step * int(rng.integers(0, round((s.high - s.low) / s.step) + 1)) for s in x.sliders} for _ in range(25)]
    for v in tries:
        p = x.draw(v)
        assert p.says and "nan" not in p.says and "inf" not in p.says and "-0%" not in p.says
        assert all(np.isfinite(np.asarray(y, float)).all() and len(a) == len(y) > 0 for _, a, y, _ in p.lines) and (p.lines or p.bars)
        learn_box.figure(p)


@lesson
def test_every_sum_accepts_its_own_answer_and_not_a_wrong_one(x):
    for seed in range(40):
        q = x.sum(np.random.default_rng(seed))
        assert math.isfinite(q.answer) and learning.marked(q, f"{q.answer:.2f}") and not learning.marked(q, f"{q.answer * 1.5 + math.copysign(1, q.answer):.2f}"), q.ask
        assert not learning.marked(q, "") and not learning.marked(q, "dunno")


@lesson
def test_questions_have_one_clear_answer(x):
    assert all(len(set(q.options)) == len(q.options) == 3 and q.why for q in x.questions)


def test_todays_examples_need_real_numbers():
    days = pd.bdate_range(end="2026-12-30", periods=300)
    rng = np.random.default_rng(2)
    shares = pd.Series(100 * np.cumprod(1 + rng.normal(0, .01, 300)), days)
    now = lessons.Now({"2Y": 4.48, "5Y": 4.65, "10Y": 5.04}, "17 December", "Gold", pd.Series(100 * np.cumprod(1 + rng.normal(0, .012, 300)), days), shares, 17.7)
    for x in lessons.LESSONS:
        if x.example:
            assert x.example(now) and "nan" not in x.example(now) and x.example(lessons.Now()) == ""                                    # says nothing if nothing loaded
    assert "Gold" in lessons.BY_SLUG["volatility"].example(now) and "4.1 times" in lessons.BY_SLUG["dv01"].example(now)


# ── What you know ──

def test_levels_rise_slowly_fall_fast_and_come_back():
    s = learning.blank()
    learning.record(s, "dv01", True, DAY)
    learning.record(s, "dv01", True, DAY)
    assert learning.level(s, "dv01") == 1 and s["level"]["dv01"]["asked"] == 2 and not learning.due(s, DAY) and learning.due(s, later(1)) == ["dv01"]         # once a day at most
    for d in (1, 4, 11, 32):
        learning.record(s, "dv01", True, later(d))
    assert learning.words(s, "dv01") == "Solid" and not learning.due(s, later(76)) and learning.due(s, later(77))
    learning.record(s, "dv01", False, later(77))
    assert learning.level(s, "dv01") == 3 and learning.due(s, later(78)) == ["dv01"]


def test_a_tick_is_checked_and_a_wrong_answer_undoes_it():
    s = learning.blank()
    learning.tick(s, ["convexity", "nonsense"])
    assert learning.words(s, "convexity") == "Ticked, not tested" and learning.due(s, DAY) == ["convexity"]
    learning.record(s, "convexity", False, DAY)
    assert learning.level(s, "convexity") == 1 and learning.words(s, "convexity") == "Learning"
    assert learning.tidy({"level": {"gone": {}}, "ticked": "x", "odd": 1}) == learning.blank() and learning.tidy(None) == learning.blank()


def test_what_comes_next():
    s, none = learning.blank(), {"kinds": Counter(), "market": ""}
    assert learning.suggest(s, none, DAY)[0].slug == "expected-value"
    bonds = {"kinds": Counter(Bonds=5, Equities=2), "market": "Gold"}
    x, why = learning.suggest(s, bonds, DAY)
    assert x.slug == "dv01" and "Bonds are what you trade most" in why
    learning.record(s, "updating-odds", False, DAY)
    assert learning.suggest(s, bonds, DAY)[0].slug == "updating-odds"                                                                   # a weak spot comes first
    done = learning.blank()
    for x in lessons.LESSONS:
        done["level"][x.slug] = {"at": 5, "right": 5, "asked": 5, "up": "", "due": "2030-01-01"}
    assert learning.suggest(done, none, DAY) is None
    for x in lessons.LESSONS:
        assert learning.ready(done, x.slug) and (learning.ready(learning.blank(), x.slug) == (not x.needs))


def test_tastes_come_from_your_own_trades():
    order = lambda market, took=True: {"market": market, "took": took}
    got = learning.tastes([{"orders": [order("Gold"), order("Gold"), order("UK gilts"), order("Silver", False)]}, None], [{"asset": "Gold"}, {"asset": "old"}], paper.kind_of, paper.MARKETS.get)
    assert got["market"] == "Gold" and got["kinds"] == Counter(Commodities=2, Bonds=1) and got["trades"] == 3
    assert learning.tastes([], [], paper.kind_of, paper.MARKETS.get)["market"] == ""


def test_a_round_asks_whats_due_first_without_repeats():
    s = learning.blank()
    learning.tick(s, ["greeks"])
    learning.record(s, "dv01", True, later(-5))
    got = learning.round_of(s, 6, np.random.default_rng(0), DAY)
    assert [slug for slug, _ in got[:2]] == ["greeks", "dv01"] and {slug for slug, _ in got} == {"greeks", "dv01"} and len({q.ask for _, q in got}) == 6
    fresh = learning.round_of(learning.blank(), 8, np.random.default_rng(0), DAY)
    assert len(fresh) == 8 and all(not lessons.BY_SLUG[slug].needs for slug, _ in fresh)


def test_reading_numbers():
    for text, x in (("3/8", .375), ("£1,200", 1200), (" -40 ", -40), ("−40", -40), ("12.5%", 12.5), ("1.2k", 1200), ("25bp", 25), ("£42m", 42), ("", None), ("1/0", None), ("x", None), ("nan", None)):
        got = learning.number(text)
        assert (got is None or math.isnan(got)) if x is None else got == pytest.approx(x), text
    half = lessons.Sum("?", 37.5, .1, "%", "")
    assert learning.marked(half, "3/8") and learning.marked(half, "37.5") and not learning.marked(half, "0.375") and not learning.marked(half, "nan")


def test_interview_questions_come_back_and_lean_to_weak_areas():
    bank = [{"q": f"{c} {k}", "category": c, "level": "Beginner"} for c in ("S&T", "Markets") for k in range(40)]
    scores = [{"question": "S&T 0", "category": "S&T", "score": 3, "day": "2026-12-30"}, {"question": "S&T 1", "category": "S&T", "score": 3, "day": "2027-01-03"}, {"question": "Markets 0", "category": "Markets", "score": 10}]
    got = learning.interview(bank, scores, 5, np.random.default_rng(0), DAY)
    assert got[0]["q"] == "S&T 0" and "S&T 1" not in [q["q"] for q in got] and len({q["q"] for q in got}) == 5                         # wrong yesterday is too soon
    many = Counter(q["category"] for seed in range(60) for q in learning.interview(bank, scores, 5, np.random.default_rng(seed), DAY)[1:])
    assert many["S&T"] > 2 * many["Markets"]
    everything = [{"question": q["q"], "category": q["category"], "score": 9, "day": "2027-01-01"} for q in bank]
    assert len(learning.interview(bank, everything, 5, np.random.default_rng(0), DAY)) == 5


# ── Timed maths ──

@pytest.mark.parametrize("kind", drills.KINDS)
def test_sets_are_different_repeatable_and_right(kind):
    a = drills.a_set(kind, 10, 3)
    assert len({q.ask for q in a}) == 10 and [q.ask for q in a] == [q.ask for q in drills.a_set(kind, 10, 3)] and a[0].ask != drills.a_set(kind, 10, 4)[0].ask
    assert all(learning.marked(q, f"{q.answer:.4f}") for seed in range(30) for q in drills.a_set(kind, 10, seed))


def test_arithmetic_answers_by_working_them_out():
    for seed in range(40):
        for q in drills.a_set("Arithmetic", 10, seed):
            if q.ask[0].isdigit() and "%" not in q.ask and "bp" not in q.ask:
                assert eval(q.ask.replace("×", "*").replace("÷", "/").replace("−", "-")) == q.answer                                   # noqa: S307  our own text


def test_probability_answers_by_simulation():
    rng = np.random.default_rng(0)
    two = (rng.integers(1, 7, (200_000, 2)).sum(axis=1) == 5).mean() * 100
    heads = (rng.integers(0, 2, (200_000, 5)).sum(axis=1) == 2).mean() * 100
    six = (rng.integers(1, 7, (200_000, 3)) == 6).any(axis=1).mean() * 100
    first, second = rng.integers(1, 7, (2, 200_000))
    asked = {q.ask: q.answer for seed in range(300) for q in drills.a_set("Probability", 10, seed)}
    near = lambda start, x: any(k.startswith(start) and abs(v - x) < .5 for k, v in asked.items())
    assert near("You roll two dice. What's the chance they add up to 5", two) and near("You flip a fair coin 5 times. What's the chance of exactly 2", heads) and near("You roll a die 3 times", six)
    assert near("You roll a die and can roll once more", np.where(first >= 4, first, second).mean())


# ── Market days ──

def test_stories_and_days():
    assert [bigdays.story(a, b) for a, b in ((-1, -5), (-1, 5), (1, -5), (1, 5))] == ["Fear", "Higher rates", "Lower rates", "Better growth"] == list(bigdays.STORIES)
    days = pd.bdate_range(end="2026-12-30", periods=400)
    rng = np.random.default_rng(5)
    shares, yields = rng.normal(0, .005, 400), rng.normal(0, .03, 400)
    shares[300], yields[300] = -.04, -.15
    lines = {"S&P 500": pd.Series(100 * np.cumprod(1 + shares), days), "US 10-year": pd.Series(4 + np.cumsum(yields), days)}
    got = bigdays.days(lines)
    assert got.loc[days[300], "story"] == "Fear" and len(got) < 80 and bigdays.days({"Gold": lines["S&P 500"]}).empty
    cut = bigdays.days({n: s.iloc[:320] for n, s in lines.items()})
    assert cut.loc[days[300]].equals(got.loc[days[300]])                                                                               # later days don't change what was normal then
    calendar = pd.DataFrame({"key": ["us_cpi"], "at": [days[300].tz_localize("UTC") + pd.Timedelta(hours=13.5)], "period": [""]})
    out = bigdays.came_out(days[300], calendar)
    text = bigdays.prompt(days[300], got.loc[days[300]], out, "my answer")
    assert out == ["US inflation (CPI)"] and "S&P 500 -4.0%" in text and "never name any event" in text and str(days[300].year) not in text


# ── The pages ──

@pytest.fixture
def desk(monkeypatch):
    saved = {}
    monkeypatch.setattr(store, "save_user", lambda user, key, value: saved.update({key: value}) or True)
    monkeypatch.setattr(learn_box, "_numbers", lambda market: lessons.Now(market=market))
    monkeypatch.setattr(ui, "tappable", lambda text, key: ui.html(text))
    monkeypatch.setattr(test_box.ai, "ready", lambda: True)
    yield saved


def show(page, query=None, **state):
    app = AppTest.from_file(str(ROOT / "views" / page), default_timeout=60)
    for k, v in (query or {}).items():
        app.query_params[k] = v
    for k, v in state.items():
        app.session_state[k] = v
    app.run()
    assert not app.exception, app.exception[0].value
    return app


words = lambda app: " ".join(m.value for m in app.markdown)
button = lambda app, label: next(b for b in app.button if b.label == label)


@lesson
def test_every_lesson_opens_and_can_be_passed(x, desk):
    app = show("concept.py", {"name": x.slug}, username="dan")
    assert x.asks.split(" ")[0] in words(app)
    key = f"check_{x.slug}"
    rng = np.random.default_rng(app.session_state[key]["n"])
    for q in x.questions:
        learning.shuffled(q, rng)
    total = x.sum(rng)
    for r, q in zip(app.radio, x.questions):
        r.set_value(q.options[0])
    app.text_input[0].set_value(f"{total.answer:.3f}")
    button(app, "Check").click().run()
    assert not app.exception and "4 out of 4" in words(app) and desk["learn"]["level"][x.slug]["at"] == 1


def test_ticking_is_saved_and_guests_arent(desk):
    app = show("concepts.py", username="dan")
    app.button_group[0].set_value(["Expected value"]) if app.button_group else None
    button(app, "Save").click().run()
    assert not app.exception and desk["learn"]["ticked"] == (["expected-value"] if app.button_group else [])
    desk.clear()
    guest = show("concepts.py")
    button(guest, "Save").click().run()
    assert not guest.exception and not desk and "Sign in to keep your progress" in words(guest)
    assert "Sign in to use the tests" in words(show("test.py"))


def test_the_lesson_questions_run_to_the_end(desk):
    app = show("test.py", username="dan", learn={"ticked": ["dv01"]})
    button(app, "Ask me eight").click().run()
    for _ in range(8):
        slug, q, options = (r := app.session_state["quiz"])["qs"][r["at"]]
        (app.radio[0] if options else app.text_input[0]).set_value(q.options[0] if options else f"{q.answer:.3f}")
        button(app, "Check").click().run()
        button(app, "Next").click().run()
        assert not app.exception
    assert "8 out of 8" in words(app) and desk["learn"]["level"]["dv01"]["at"] == 4


def test_the_clock_counts(desk, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(test_box, "NOW", lambda: now[0])
    app = show("test.py", {"part": "maths"}, username="dan")
    button(app, "Start ten questions").click().run()
    for k in range(10):
        r = app.session_state["drill"]
        now[0] += 200 if k == 9 else 10                                                                                                # the last one's too slow
        q = r["qs"][k]
        if k == 9:
            app.run()                                                                                                                  # the clock runs out on its own
        else:
            app.text_input[0].set_value(f"{q.answer:.3f}")
            button(app, "Next").click().run()
        assert not app.exception
    assert desk["learn"]["maths"][0]["right"] == 9 and desk["learn"]["maths"][0]["of"] == 10 and "Out of time" in words(app)
    app.run()
    assert len(desk["learn"]["maths"]) == 1                                                                                            # looking again doesn't save it twice


def test_an_interview_round(desk, monkeypatch):
    monkeypatch.setattr(test_box.ai, "ask", lambda *a, **k: {"score": 4, "right": "The <b>idea</b>", "missing": "$5m", "model_answer": "x", "follow_up": "y"})
    app = show("test.py", {"part": "interview"}, username="dan")
    button(app, "Start").click().run()
    for _ in range(3):
        app.text_area[0].set_value("An answer")
        button(app, "Mark it").click().run()
        assert not app.exception
    assert len(desk["prep_scores"]) == 3 and desk["prep_scores"][0]["day"] and "Average 4.0" in app.success[0].value


def test_a_market_day(desk, monkeypatch):
    days = pd.bdate_range(end="2026-12-30", periods=3)
    frame = pd.DataFrame({"S&P 500": [-2.0, 2, 2], "US 10-year": [-9.0, 8, -9], "story": ["Fear", "Better growth", "Lower rates"]}, days)
    monkeypatch.setattr(test_box, "_days", lambda: frame)
    monkeypatch.setattr(live, "release_dates", lambda: releases.dates())
    app = show("test.py", {"part": "moves"}, username="dan")
    day = pd.Timestamp(app.session_state["move"]["day"])
    app.radio[0].set_value(frame.loc[day, "story"])
    button(app, "Check").click().run()
    assert not app.exception and "**Right.**" in words(app) and desk["learn"]["moves"] == [{"day": desk["learn"]["moves"][0]["day"], "date": day.date().isoformat(), "right": True}]
    monkeypatch.setattr(test_box.ai, "ask", lambda prompt, *a, **k: {"score": 11, "right": "a", "missing": "b", "model_answer": "c"})
    app.text_area[0].set_value("People were scared")
    button(app, "Mark it").click().run()
    assert not app.exception and "10/10" in words(app)
    button(app, "Another day").click().run()
    assert not app.exception and pd.Timestamp(app.session_state["move"]["day"]) != day
