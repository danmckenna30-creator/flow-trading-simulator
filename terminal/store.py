"""Google Sheets storage: the morning brief and signed-in users' data.

Uses the same sheet and tabs as version 1, so saved ideas and scores carry over.
Without credentials every function quietly does nothing, so the app runs locally.
"""
from __future__ import annotations

import json
import logging
import os
import tomllib

import pandas as pd
import streamlit as st


log = logging.getLogger(__name__)
SHEET = "MacroNewsData"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]


def _key(text: str) -> dict | None:
    """The Google key, as the file Google gives you or as it's written in Streamlit's secrets. None if it's neither."""
    for read in (json.loads, tomllib.loads):
        try:
            found = read(text)
            found = found.get("gcp_service_account", found)
            return found if found.get("private_key") else None
        except Exception:
            continue
    return None


def _credentials() -> dict | None:
    if os.environ.get("GCP_SERVICE_ACCOUNT_JSON"):
        return _key(os.environ["GCP_SERVICE_ACCOUNT_JSON"])
    try:
        return dict(st.secrets["gcp_service_account"])
    except Exception:
        return None


def available() -> bool:
    return _credentials() is not None


@st.cache_resource(ttl=3000, show_spinner=False)
def _sheet():
    import gspread
    from google.oauth2.service_account import Credentials
    return gspread.authorize(Credentials.from_service_account_info(_credentials(), scopes=SCOPES)).open(SHEET)


def _tab(name: str, headers: list[str]):
    import gspread
    try:
        return _sheet().worksheet(name)
    except gspread.WorksheetNotFound:
        tab = _sheet().add_worksheet(title=name, rows=2000, cols=max(len(headers), 3))
        tab.append_row(headers)
        return tab


def _safely(what: str, action, default=None):
    if not available():
        return default
    try:
        return action()
    except Exception as e:  # the type only: messages can contain request details
        log.warning("Sheets: could not %s (%s)", what, type(e).__name__)
        return default


# ── Small key-value tabs ───────────────────────────────────────────────────

def _read_pairs(name: str) -> dict:
    return _safely(f"read {name}", lambda: {r["key"]: r["value"] for r in _tab(name, ["key", "value"]).get_all_records()}, {})


def _write_pair(name: str, key: str, value: str) -> bool:
    def action():
        tab = _tab(name, ["key", "value"])
        for i, r in enumerate(tab.get_all_records(), start=2):
            if r["key"] == key:
                tab.update_cell(i, 2, value)
                return True
        tab.append_row([key, value])
        return True
    return _safely(f"write {name}", action, False)


# ── The morning brief ──────────────────────────────────────────────────────

@st.cache_data(ttl=60, show_spinner=False)
def load_morning() -> dict | None:
    try:
        return json.loads(_read_pairs("morning")["brief"])
    except Exception:
        return None


def save_morning(brief: dict) -> bool:
    """Save the latest, and keep every one with the time it was made, so it could be tested later. True if it was saved."""
    text = json.dumps(brief)
    done = _write_pair("morning", "brief", text)
    _safely("keep the brief", lambda: _tab("morning_archive", ["day", "made", "brief"]).append_row([brief["day"], brief["made"], text]))
    load_morning.clear()
    return done


def morning_tries(day: pd.Timestamp) -> int | None:
    """How many times today's has been asked for. None if the sheet can't be read, so nothing is spent on a guess."""
    def action():
        kept = {r["key"]: r["value"] for r in _tab("morning", ["key", "value"]).get_all_records()}
        when, _, count = str(kept.get("tries", "")).partition("|")
        return int(count) if when == day.date().isoformat() else 0
    return _safely("read the tries", action)


@st.cache_data(ttl=300, show_spinner=False)
def tries_seen(day: pd.Timestamp) -> int:
    """The same, kept for a few minutes, for deciding whether to show a button."""
    tries = morning_tries(day)
    return 99 if tries is None else tries


def count_morning_try(day: pd.Timestamp) -> bool:
    tries = morning_tries(day)
    tries_seen.clear()
    return tries is not None and _write_pair("morning", "tries", f"{day.date().isoformat()}|{tries + 1}")


# ── Signed-in users ────────────────────────────────────────────────────────

def load_user(username: str) -> dict | None:
    """None if it failed, so a bad moment never looks like an empty account and gets saved over."""
    def action():
        rows = _tab("user_data", ["username", "key", "value"]).get_all_records()
        return {r["key"]: json.loads(r["value"]) for r in rows if str(r["username"]) == username and r["value"]}
    return _safely("load user", action) if available() else {}


def every_user() -> dict[str, dict] | None:
    """Everything saved for everyone, for the morning alerts. None if it failed."""
    def action():
        out: dict[str, dict] = {}
        for r in _tab("user_data", ["username", "key", "value"]).get_all_records():
            if r["value"]:
                out.setdefault(str(r["username"]), {})[r["key"]] = json.loads(r["value"])
        return out
    return _safely("load users", action)


def save_user(username: str, key: str, value) -> bool:
    """True if it was saved."""
    def action():
        tab = _tab("user_data", ["username", "key", "value"])
        text = json.dumps(value)
        for i, r in enumerate(tab.get_all_records(), start=2):
            if str(r["username"]) == username and r["key"] == key:
                tab.update_cell(i, 3, text)
                return True
        tab.append_row([username, key, text])
        return True
    return _safely("save user", action, False)
