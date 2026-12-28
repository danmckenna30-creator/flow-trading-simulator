"""Signing in and staying signed in."""
import json
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st

from streamlit.testing.v1 import AppTest
from terminal import account, store

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sheet(monkeypatch):
    """One user, what's saved for them, and a session that's just a dictionary."""
    saved = {"trade_ideas": [{"id": 1}]}
    monkeypatch.setattr(account, "S", {})
    monkeypatch.setattr(account, "password_of", {"dan": "made-up"}.get)
    monkeypatch.setattr(store, "load_user", lambda name: json.loads(json.dumps(saved)))
    monkeypatch.setattr(store, "save_user", lambda name, key, value: saved.update({key: value}) or True)
    return saved


def comes_back(token):
    """A new visit, where the browser hands over what it kept."""
    account.S.clear()
    assert account.waiting() == {"job": "read"}
    account.S["remember_me"] = {"reply": json.dumps({"job": "read", "token": token})}
    account.heard()


def made(sheet):
    account.remember("dan", sheet.get(account.PASSES))
    return account.S["remember_job"]["token"]


def test_a_remembered_browser_is_signed_in(sheet):
    token = made(sheet)
    assert token not in json.dumps(sheet) and "made-up" not in token                     # the sheet can't be used to get in, and the browser has no password
    comes_back(token)
    assert account.S["username"] == "dan" and account.S["trade_ideas"] == [{"id": 1}] and account.PASSES not in account.S
    assert account.waiting() == {"job": "rest"}


def test_passes_that_are_no_good(sheet, monkeypatch):
    token = made(sheet)
    for bad in (token[:-1] + ("a" if token[-1] != "a" else "b"), "nobody:x", "dan:", "x"):
        comes_back(bad)
        assert "username" not in account.S and account.waiting() == {"job": "clear"}
    comes_back("")
    assert "username" not in account.S and account.waiting() == {"job": "rest"}
    monkeypatch.setattr(account, "password_of", {"dan": "changed"}.get)                  # a new password cancels it
    comes_back(token)
    assert "username" not in account.S


def test_a_pass_runs_out(sheet):
    token = made(sheet)
    sheet[account.PASSES][0]["until"] = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=1)).isoformat()
    comes_back(token)
    assert "username" not in account.S and account.waiting() == {"job": "clear"}


def test_when_the_sheet_is_down(sheet, monkeypatch):
    token = made(sheet)
    monkeypatch.setattr(store, "load_user", lambda name: None)
    comes_back(token)
    assert "username" not in account.S and account.waiting() == {"job": "rest"} and "Nothing you've saved is lost" in account.S["remember_note"]    # the pass is kept
    account.S.clear()
    monkeypatch.setattr(store, "save_user", lambda *a: False)
    account.remember("dan", None)
    assert "remember_job" not in account.S and "couldn't be remembered" in account.S["remember_note"]


def test_signing_out_cancels_only_this_browser(sheet, monkeypatch):
    phone, laptop = made(sheet), made(sheet)
    monkeypatch.setattr(st, "rerun", lambda: None)
    comes_back(laptop)
    account.sign_out()
    assert account.outside() and account.waiting() == {"job": "clear"} and len(sheet[account.PASSES]) == 1
    comes_back(laptop)
    assert account.outside()
    comes_back(phone)
    assert account.S["username"] == "dan"


def test_only_so_many_devices_and_old_answers_are_ignored(sheet):
    tokens = [made(sheet) for _ in range(account.MOST_DEVICES + 2)]
    assert len(sheet[account.PASSES]) == account.MOST_DEVICES
    comes_back(tokens[0])
    assert account.outside()
    account.S["remember_read"] = True
    account.S.pop("remember_job", None)
    account.S["remember_me"] = {"reply": json.dumps({"job": "read", "token": tokens[-1]})}
    account.heard()
    assert account.outside()


def test_an_account_that_would_not_load(monkeypatch):
    monkeypatch.setattr(store, "available", lambda: True)
    monkeypatch.setattr(store, "_tab", lambda *a: 1 / 0)
    assert store.load_user("dan") is None
    app = AppTest.from_file(str(ROOT / "views" / "account.py"), default_timeout=60)
    app.secrets["users"] = {"dan": "made-up"}
    app = app.run()
    app.text_input[0].set_value("dan")
    app.text_input[1].set_value("made-up")
    app = next(b for b in app.button if b.label == "Sign in").click().run()
    assert not app.exception and "username" not in app.session_state and "Nothing you've saved is lost" in app.error[0].value


def test_the_page_is_known_before_the_browser_answers():
    """On the live site an early answer was lost, and sent people to the home page."""
    text = (ROOT / "dashboard.py").read_text()
    assert text.index("st.navigation(") < text.index("account.browser()") < text.index("page.run()")
    assert "setInterval" in account.SCRIPT                                               # and it repeats itself until it's heard
