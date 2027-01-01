"""The morning brief: right day, only checked stories, only when signed in, and never more than two paid tries a day. And the podcasts."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from terminal import live, morning, morning_box, podcasts, store

ROOT = Path(__file__).resolve().parents[1]
DAY = pd.Timestamp("2027-01-05")                        # a Tuesday
utc = lambda text: pd.Timestamp(text, tz="UTC")


def story(n=1, **k):
    return {"headline": f"Fed holds rates {n}", "what": "It kept rates where they were.", "why": "Yields could fall.", "url": f"https://www.reuters.com/a/{n}?utm_source=openai",
            "source": "Reuters", "published": "2027-01-05", "subject": "Central banks", "markets": ["Gold", "Bitcoin"]} | k


def reply(stories, sources=None, text=None):
    """What OpenAI's Responses API sends back."""
    sources = [s["url"].split("?")[0] for s in stories] if sources is None else sources
    return {"id": "r", "object": "response", "created_at": 1, "model": "m", "status": "completed", "parallel_tool_calls": True, "tool_choice": "auto", "tools": [], "output": [
        {"type": "web_search_call", "id": "w", "status": "completed", "action": {"type": "search", "query": "fed", "sources": [{"type": "url", "url": u} for u in sources]}},
        {"type": "web_search_call", "id": "x", "status": "completed", "action": {"type": "open_page", "url": "https://www.bankofengland.co.uk/news/1"}},
        {"type": "message", "id": "m", "status": "completed", "role": "assistant", "content": [{"type": "output_text", "annotations": [], "text": text or json.dumps({"stories": stories})}]}],
        "usage": {"input_tokens": 50_000, "input_tokens_details": {"cached_tokens": 10_000}, "output_tokens": 2_000, "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 52_000}}


@pytest.fixture
def server(monkeypatch):
    """A stand-in for Claude and OpenAI, so the real library builds the request and reads the reply."""
    got = {"asked": [], "status": 200, "body": reply([story()])}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            got["asked"].append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            body = json.dumps(got["body"].pop(0) if isinstance(got["body"], list) else got["body"]).encode()
            self.send_response(got["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    stand_in = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=stand_in.serve_forever, daemon=True).start()
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_BASE_URL", f"http://127.0.0.1:{stand_in.server_port}/v1")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{stand_in.server_port}")
    yield got
    stand_in.shutdown()


def test_the_right_days_brief_is_showing():
    day = lambda text: str(morning.edition(utc(text)).date())
    assert day("2027-01-05 07:29") == "2027-01-04" and day("2027-01-05 07:30") == "2027-01-05"
    assert day("2027-01-09 12:00") == day("2027-01-10 12:00") == day("2027-01-11 07:00") == "2027-01-08"        # the weekend shows Friday's
    assert day("2027-07-06 06:30") == "2027-07-06"                                                               # 7:30 in summer is 6:30 UTC
    assert morning.window(pd.Timestamp("2027-01-11")) == pd.Timestamp("2027-01-08 07:30")                        # Monday covers the weekend
    due = lambda text, brief=None: morning.is_due(utc(text), brief)
    assert due("2027-01-05 08:00") and not due("2027-01-05 08:00", {"day": "2027-01-05"}) and due("2027-01-05 08:00", {"day": "2027-01-04"})
    assert not due("2027-01-09 12:00") and not due("2027-01-05 06:00")


def test_the_request_and_the_reply_through_the_real_library(server):
    made = morning.write(DAY, "key", "some-model", "openai")
    path, asked = server["asked"][0]
    assert path == "/v1/responses" and len(server["asked"]) == 1 and asked["model"] == "some-model" and asked["max_tool_calls"] == morning.SEARCHES
    assert "ft.com" in asked["tools"][0]["filters"]["blocked_domains"] and "Monday 04 January 2027, 07:30" in asked["input"]
    assert [s["headline"] for s in made["stories"]] == ["Fed holds rates 1"] and made["stories"][0]["source"] == "reuters.com" and made["stories"][0]["markets"] == ["Gold"]
    assert made["cost"] == pytest.approx(.01 + (40_000 * .75 + 10_000 * .075 + 2_000 * 4.5) / 1e6, abs=1e-4) and made["day"] == "2027-01-05"


@pytest.mark.parametrize("change", [{"url": "https://www.reuters.com/made-up"}, {"url": "https://www.ft.com/content/1"}, {"url": "javascript:alert(1)"}, {"url": "http://www.reuters.com/a/1"},
                                    {"published": "2027-01-01"}, {"published": "2027-01-06"}, {"published": "recently"}, {"what": ""}], ids=str)
def test_a_story_that_fails_a_check_is_left_out(change):
    pages = {"reuters.com/a/1", "ft.com/content/1"}
    good = story()
    assert morning.stories(json.dumps({"stories": [good]}), pages, DAY) and not morning.stories(json.dumps({"stories": [story(**change)]}), pages, DAY)


def test_the_list_is_short_without_repeats_and_reads_cleanly():
    many = [story(n) for n in range(12)]
    pages = {f"reuters.com/a/{n}" for n in range(12)}
    assert len(morning.stories("Here you go:\n```json\n" + json.dumps({"stories": [many[0], *many]}) + "\n```", pages, DAY)) == morning.MOST
    said = morning.stories(json.dumps({"stories": [story(what="Rates held ([reuters.com](https://x.y)).")]}), pages, DAY)[0]["what"]
    assert "http" not in said and "[" not in said
    for wrong in ("Sorry, I can't", '{"items": []}', "{not json}"):
        with pytest.raises(morning.Failed):
            morning.stories(wrong, pages, DAY)


@pytest.mark.parametrize("status, code, says", [(429, "insufficient_quota", "out of credit"), (429, "rate_limit_exceeded", "limiting"), (401, "invalid_api_key", "wouldn't accept"), (400, "bad", "didn't accept"),
                                               (500, "x", "didn't answer")])
def test_each_problem_says_what_to_do_and_is_only_asked_once(server, status, code, says):
    server.update(status=status, body={"error": {"message": "secret-looking detail", "type": code, "code": code, "param": None}})
    with pytest.raises(morning.Failed, match=says) as e:
        morning.write(DAY, "key", service="openai")
    assert "secret" not in str(e.value) and len(server["asked"]) == 1


# ── Claude ──

def claude_reply(blocks, stop="end_turn", **use):
    """What Claude's Messages API sends back."""
    return {"id": "m", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "stop_reason": stop, "stop_sequence": None, "content": blocks,
            "usage": {"input_tokens": 40_000, "output_tokens": 2_000, "cache_read_input_tokens": 10_000, "cache_creation_input_tokens": 0, "server_tool_use": {"web_search_requests": 3, "web_fetch_requests": 0}} | use}


def search(url):
    return [{"type": "text", "text": "I'll look for {more} news."}, {"type": "server_tool_use", "id": "s", "name": "web_search", "input": {"query": "fed"}},
            {"type": "web_search_tool_result", "tool_use_id": "s", "content": [{"type": "web_search_result", "url": url, "title": "t", "page_age": "1 day ago", "encrypted_content": "abc"}]}]


def words(text):
    """Claude splits its answer wherever it cites a page."""
    half = len(text) // 2
    return [{"type": "text", "text": text[:half], "citations": None}, {"type": "text", "text": text[half:], "citations": None}]


def test_claude_is_asked_properly_and_its_answer_is_read(server):
    server["body"] = claude_reply([*search("https://www.reuters.com/a/1"), *words(json.dumps({"stories": [story(), story(2)]}))])
    made = morning.write(DAY, "key")
    path, asked = server["asked"][0]
    tool = asked["tools"][0]
    assert path == "/v1/messages" and len(server["asked"]) == 1 and asked["model"] == "claude-haiku-5-5" and tool["max_uses"] == 8 and "ft.com" in tool["blocked_domains"]
    assert [s["headline"] for s in made["stories"]] == ["Fed holds rates 1"] and made["dropped"] == 1                       # the second one's page never came up in the search
    assert made["cost"] == pytest.approx(.03 + (40_000 * .1 + 10_000 * .01 + 2_000 * .5) / 1e6, abs=1e-4)


def test_claude_carries_on_after_a_pause_and_both_parts_are_paid_for(server):
    server["body"] = [claude_reply(search("https://www.reuters.com/a/1"), "pause_turn"), claude_reply(words(json.dumps({"stories": [story()]})))]
    made = morning.write(DAY, "key")
    again = server["asked"][1][1]["messages"]
    assert len(made["stories"]) == 1 and [m["role"] for m in again] == ["user", "assistant"] and again[1]["content"][2]["content"][0]["encrypted_content"] == "abc" and made["cost"] > .06
    server["asked"].clear()
    server["body"] = claude_reply(search("https://www.reuters.com/a/1"), "pause_turn")
    with pytest.raises(morning.Failed):
        morning.write(DAY, "key")
    assert len(server["asked"]) == morning.PARTS                                                                            # it can't go round for ever


def test_a_long_request_costs_more_and_a_failed_search_is_fine(server):
    use = {"input_tokens": 150_000, "output_tokens": 1_000}
    assert morning.claude_cost(use, "claude-haiku-5-5") == pytest.approx((150_000 * .5 + 1_000 * 2.5) / 1e6) and morning.claude_cost(use, "claude-sonnet-5-6") == pytest.approx(.31)
    failed = {"type": "web_search_tool_result", "tool_use_id": "s", "content": {"type": "web_search_tool_result_error", "error_code": "unavailable"}}
    server["body"] = claude_reply([*search("https://www.reuters.com/a/1"), failed, *words(json.dumps({"stories": [story()]}))])
    assert len(morning.write(DAY, "key")["stories"]) == 1


@pytest.mark.parametrize("status, message, says", [(402, "x", "out of credit"), (400, "Your credit balance is too low", "out of credit"), (400, "You have reached your specified API usage limits", "spending limit"),
                                                  (401, "x", "wouldn't accept"), (404, "x", "can't use claude-haiku-5-5"), (429, "x", "limiting"), (400, "web search is not enabled", "web search is not enabled"), (529, "x", "didn't answer")])
def test_each_claude_problem_says_what_to_do(server, status, message, says):
    server.update(status=status, body={"type": "error", "error": {"type": "e", "message": message}})
    with pytest.raises(morning.Failed, match=says):
        morning.write(DAY, "key")
    assert len(server["asked"]) == 1


def test_the_other_ai_features_use_claude_once_theres_a_key(server, monkeypatch):
    from terminal import ai
    keys = {"OPENAI_API_KEY": "o"}
    monkeypatch.setattr(ai, "_secret", lambda name, default="": keys.get(name, default))
    assert ai.service() == ("openai", "o")
    keys["ANTHROPIC_API_KEY"] = "c"
    assert ai.service() == ("claude", "c")
    server["body"] = claude_reply([{"type": "thinking", "thinking": "hm", "signature": "s"}, {"type": "text", "text": '```json\n{"score": 7}\n```'}])
    assert ai.ask("Mark this", 600, as_json=True, counted=False) == {"score": 7}
    asked = server["asked"][0][1]
    assert server["asked"][0][0] == "/v1/messages" and asked["max_tokens"] == 600 + ai.THINKING and "temperature" not in asked


# ── On the page ──

class Tab:
    def __init__(self, headers):
        self.rows = [headers]

    def get_all_records(self):
        return [dict(zip(self.rows[0], r)) for r in self.rows[1:]]

    def append_row(self, row):
        self.rows.append([str(x) for x in row])

    def update_cell(self, row, col, value):
        self.rows[row - 1][col - 1] = str(value)


SCRIPT = """
from terminal import morning_box
morning_box.show()
morning_box.listen()
"""


@pytest.fixture
def desk(monkeypatch):
    st.cache_data.clear(), st.cache_resource.clear()
    tabs, wrote = {}, []
    monkeypatch.setattr(store, "available", lambda: True)
    monkeypatch.setattr(store, "_tab", lambda name, headers: tabs.setdefault(name, Tab(headers)))
    monkeypatch.setattr(morning_box.ai, "_secret", lambda name, default="": "key" if name == "ANTHROPIC_API_KEY" else default)
    monkeypatch.setattr(morning_box, "clock", lambda: utc("2027-01-05 08:00"))
    monkeypatch.setattr(live, "podcasts", lambda: {})
    monkeypatch.setattr(morning_box.ui, "tappable", lambda text, key: morning_box.ui.html(text))                      # so the test can read it
    now = lambda target, args, daemon: SimpleNamespace(start=lambda: target(*args))               # straight away, not in the background
    monkeypatch.setattr(morning_box, "threading", SimpleNamespace(Thread=now, Lock=threading.Lock))
    monkeypatch.setattr(morning, "write", lambda day, key, model, service: wrote.append((day, service)) or {"day": day.date().isoformat(), "made": "2027-01-05T08:01:00+00:00", "model": morning.MODELS[service], "cost": .17, "dropped": 0,
                        "stories": morning.stories(json.dumps({"stories": [story(headline="<b>Fed</b> holds")]}), {"reuters.com/a/1"}, day)})
    yield {"tabs": tabs, "wrote": wrote, "patch": monkeypatch}
    st.cache_data.clear(), st.cache_resource.clear()


def visit(user=None):
    app = AppTest.from_string(SCRIPT, default_timeout=30)
    if user:
        app.session_state["username"] = user
    app.run()
    assert not app.exception
    return app, " ".join(m.value for m in app.markdown)


def test_a_guest_sees_no_brief_and_cant_start_one(desk):
    visit("dan")
    app, text = visit()
    assert len(desk["wrote"]) == 1 and "Fed" not in text and "Morning brief" not in text and not app.button and "Podcasts" in text and "open.spotify.com/show/" in text
    desk["tabs"].clear(), st.cache_data.clear()
    visit()
    assert len(desk["wrote"]) == 1


def test_signing_in_writes_it_once_and_keeps_it(desk):
    app, _ = visit("dan")
    for _ in range(3):
        app, text = visit("dan")
    assert len(desk["wrote"]) == 1 and "&lt;b&gt;Fed&lt;/b&gt; holds" in text and "<b>Fed" not in text and "href='https://www.reuters.com/a/1" in text and "by Claude for about 17 US cents" in text and "data-open='Gold'" in text
    assert len(desk["tabs"]["morning_archive"].rows) == 2
    app.button(key="morning_again").click().run()
    app, _ = visit("dan")
    assert len(desk["wrote"]) == 2 and not app.button                                            # two a day is the most


def test_a_failure_is_said_and_never_repeats_by_itself(desk):
    def broke(*a):
        desk["wrote"].append(1)
        raise morning.Failed("Your OpenAI account is out of credit.")

    desk["patch"].setattr(morning, "write", broke)
    for _ in range(3):
        visit("dan")
    app, _ = visit("dan")
    assert len(desk["wrote"]) == 1 and "out of credit" in app.warning[0].value and app.button(key="morning_again").label == "Try again"
    st.cache_resource.clear()                                                                    # the app restarts and forgets
    app, text = visit("dan")
    assert len(desk["wrote"]) == 1 and "didn&#x27;t finish" in text.replace("didn't", "didn&#x27;t") and app.button(key="morning_again").label == "Try again"
    desk["patch"].setattr(morning_box, "clock", lambda: utc("2027-01-06 08:00"))
    visit("dan")
    assert len(desk["wrote"]) == 2                                                               # a new day gets its own go


def test_nothing_is_spent_if_the_sheet_cant_be_read(desk):
    desk["patch"].setattr(store, "_tab", lambda *a: 1 / 0)
    visit("dan")
    assert not desk["wrote"]


def test_weekends_and_early_mornings_show_the_last_one(desk):
    for when in ("2027-01-09 12:00", "2027-01-11 07:00"):
        desk["patch"].setattr(morning_box, "clock", lambda when=when: utc(when))
        visit("dan")
    assert not desk["wrote"]


# ── Podcasts ──

FEED = """<rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><copyright>no analysis</copyright>
<item><title>Old</title><pubDate>Mon, 28 Dec 2026 06:40:00 GMT</pubDate><description>x</description></item>
<item><title>Rates &amp; oil</title><pubDate>Wed, 30 Dec 2026 06:42:00 GMT</pubDate><itunes:duration>997</itunes:duration>
<description><![CDATA[<p>Your morning briefing. All the news. On today's podcast: (1) The Fed held rates.</p> See omnystudio.com/listener for privacy.]]></description></item></channel></rss>"""


def test_the_newest_episode_and_the_start_of_its_notes():
    e = podcasts.latest(FEED.encode())
    assert e["title"] == "Rates & oil" and e["minutes"] == 17 and e["notes"] == "(1) The Fed held rates."
    assert podcasts.minutes("00:05:24") == 5 and podcasts.minutes(None) is None and podcasts.minutes("soon") is None
    long = podcasts.opening("Our economist explains. " * 40 + "----- Transcript ----- Hello")
    assert len(long) <= podcasts.SHORT + 1 and long.endswith("…") and podcasts.opening("Short one. ----- Transcript ----- Hello") == "Short one."


def test_one_broken_feed_doesnt_lose_the_others(monkeypatch):
    class Good:
        content = FEED.encode()
        raise_for_status = staticmethod(lambda: None)

    monkeypatch.setattr(podcasts.requests, "get", lambda url, **k: Good if "art19" in url else 1 / 0)
    assert list(podcasts.episodes()) == ["Thoughts on the Market"]


def test_nothing_from_a_podcast_reaches_the_ai():
    assert "podcast" not in (ROOT / "terminal" / "morning.py").read_text(encoding="utf-8").lower()
    assert all(s["spotify"].startswith("https://open.spotify.com/show/") for s in podcasts.SHOWS)
