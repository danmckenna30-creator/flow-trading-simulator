"""Google Sheets, tested against stand-ins that behave the same way."""
import json

import pandas as pd
import pytest
import streamlit as st

from terminal import ai, store


class FakeTab:
    def __init__(self, rows=()):
        self.rows = [list(map(str, r)) for r in rows]

    def get_all_records(self):
        head, *body = self.rows or [[]]
        return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in body]

    def append_row(self, row):
        self.rows.append(list(map(str, row)))

    def append_rows(self, rows, value_input_option=None):
        self.rows += [list(map(str, r)) for r in rows]

    def update_cell(self, row, col, value):
        self.rows[row - 1][col - 1] = str(value)

    def clear(self):
        self.rows = []


@pytest.fixture
def sheet(monkeypatch):
    tabs = {}

    def tab(name, headers):
        return tabs.setdefault(name, FakeTab([headers]))

    monkeypatch.setattr(store, "available", lambda: True)
    monkeypatch.setattr(store, "_tab", tab)
    st.cache_data.clear()
    yield tabs
    st.cache_data.clear()



def test_users_only_see_their_own_data(sheet):
    store.save_user("dan", "trade_ideas", [{"id": 1}])
    store.save_user("sam", "trade_ideas", [{"id": 2}])
    store.save_user("dan", "trade_ideas", [{"id": 3}])
    assert store.load_user("dan") == {"trade_ideas": [{"id": 3}]}
    assert store.load_user("sam") == {"trade_ideas": [{"id": 2}]}


def test_a_broken_sheet_never_crashes_a_page(monkeypatch):
    st.cache_data.clear()

    def broken(*a):
        raise ConnectionError("secret-looking details")

    monkeypatch.setattr(store, "available", lambda: True)
    monkeypatch.setattr(store, "_tab", broken)
    assert store.load_morning() is None and store.load_user("dan") is None and not store.save_morning({"day": "x", "made": "x"})
    assert store.morning_tries(pd.Timestamp("2027-01-04")) is None and not store.count_morning_try(pd.Timestamp("2027-01-04"))


def test_ai_limits(monkeypatch):
    st.cache_resource.clear()
    state = {}
    monkeypatch.setattr(ai.st, "session_state", state)
    for _ in range(ai.GUEST_LIMIT):
        ai._spend()
    with pytest.raises(ai.Unavailable):
        ai._spend()
    state.clear()
    ai._usage()["calls"] = ai.DAILY_LIMIT
    with pytest.raises(ai.Unavailable):
        ai._spend()
    st.cache_resource.clear()


def test_content_files_are_valid():
    from terminal.feeds import DATA
    from terminal.signals import THEMES
    practice = json.loads((DATA / "practice.json").read_text(encoding="utf-8"))
    assert set(json.loads((DATA / "themes.json").read_text(encoding="utf-8"))) == set(THEMES)
    assert sum(len(q) for levels in practice["questions"].values() for q in levels.values()) == 90
