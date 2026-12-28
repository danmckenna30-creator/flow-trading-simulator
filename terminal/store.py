"""Google Sheets storage: headlines, the latest AI read, and signed-in users' data.

Uses the same sheet and tabs as version 1, so saved ideas and scores carry over.
Without credentials every function quietly does nothing, so the app runs locally.
"""
from __future__ import annotations

import json
import logging
import os
import tomllib
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from . import signals

log = logging.getLogger(__name__)
SHEET = "MacroNewsData"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
NEWS_COLUMNS = ["id", "date", "source", "headline", "sentiment", "relevance", "topic", "escalate", "url"]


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


# ── Headlines ──────────────────────────────────────────────────────────────

@st.cache_data(ttl=60, show_spinner=False)
def load_news() -> pd.DataFrame:
    """Market headlines from the last 24 hours. Anything off topic stays in the sheet but isn't shown."""
    records = _safely("load news", lambda: _tab("news", NEWS_COLUMNS).get_all_records(), [])
    frame = pd.DataFrame(records, columns=NEWS_COLUMNS if not records else None)
    if frame.empty:
        return frame
    frame["date"] = pd.to_datetime(frame["date"], utc=True, errors="coerce")
    frame["sentiment"] = pd.to_numeric(frame["sentiment"], errors="coerce")
    frame["relevance"] = [signals.relevance(h) for h in frame["headline"]]
    recent = frame["date"] >= datetime.now(timezone.utc) - timedelta(hours=24)
    return frame[recent & (frame["relevance"] > 0)].sort_values("date", ascending=False).reset_index(drop=True)


def save_news(rows: list[dict]) -> None:
    """Add headlines, keep a permanent copy, and trim the live tab to 24 hours.

    The archive is what makes a news strategy testable later: version 1 deleted
    everything after a day.
    """
    def action():
        tab = _tab("news", NEWS_COLUMNS)
        records = tab.get_all_records()
        known = {str(r["id"]) for r in records}
        fresh = [[str(r.get(c, "")) for c in NEWS_COLUMNS] for r in rows if str(r["id"]) not in known]
        if fresh:
            _tab("news_archive", NEWS_COLUMNS).append_rows(fresh, value_input_option="RAW")
        cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=24)
        keep = [[str(r.get(c, "")) for c in NEWS_COLUMNS] for r in records
                if not pd.to_datetime(r["date"], utc=True, errors="coerce") < cutoff]
        tab.clear()
        tab.append_rows([NEWS_COLUMNS] + keep + fresh, value_input_option="RAW")
        load_news.clear()
    if rows:
        _safely("save news", action)


# ── Small key-value tabs ───────────────────────────────────────────────────

def _read_pairs(name: str) -> dict:
    return _safely(f"read {name}", lambda: {r["key"]: r["value"] for r in _tab(name, ["key", "value"]).get_all_records()}, {})


@st.cache_data(ttl=60, show_spinner=False)
def load_analysis() -> dict | None:
    """The last AI read of the headlines, with when it was made."""
    pairs = _read_pairs("gpt_analysis")
    try:
        return {**json.loads(pairs["gpt_analysis"]), "saved_at": pd.to_datetime(pairs.get("saved_at"), utc=True)}
    except Exception:
        return None


def save_analysis(analysis: dict) -> None:
    def action():
        tab = _tab("gpt_analysis", ["key", "value"])
        tab.clear()
        tab.append_rows([["key", "value"], ["gpt_analysis", json.dumps(analysis)],
                         ["saved_at", str(pd.Timestamp.now(tz="UTC"))]])
        load_analysis.clear()
    _safely("save analysis", action)


@st.cache_data(ttl=60, show_spinner=False)
def last_checked() -> pd.Timestamp | None:
    value = pd.to_datetime(_read_pairs("app_status").get("last_checked"), utc=True, errors="coerce")
    return None if pd.isna(value) else value


def save_last_checked() -> None:
    def action():
        tab = _tab("app_status", ["key", "value"])
        keys = [r["key"] for r in tab.get_all_records()]
        now = str(pd.Timestamp.now(tz="UTC"))
        if "last_checked" in keys:
            tab.update_cell(keys.index("last_checked") + 2, 2, now)
        else:
            tab.append_row(["last_checked", now])
        last_checked.clear()
    _safely("save status", action)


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
