"""Signing in, staying signed in, and the welcome screen.

"Remember me" keeps a long random pass in the browser, and a scrambled copy of it with the account. The password is part of the
scrambling, so changing it cancels every pass. Streamlit's hosting doesn't reliably let an app read cookies, so the pass is in the
browser's own storage, and a small script passes it over.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets

import pandas as pd
import streamlit as st

from . import notify, store, ui

S = st.session_state
SAVED = ("trade_ideas", "prep_scores", "crowd_calls", "live_calls", "rule_calls", "paper", "paper_past", "rule_settings", "rule_tries", "lab_log", "adapt_log", "running", "alerts", "alerts_state", "front_gauge", "learn")
PASSES, DAYS, MOST_DEVICES, MOST_TRIES = "remembered", 30, 10, 5
DOWN = "Couldn't load your account just now, so you're not signed in. Nothing you've saved is lost. Try again in a minute."


def password_of(username: str) -> str | None:
    try:
        return str(st.secrets["users"][username])
    except Exception:
        return None


def matches(username: str, password: str) -> bool:
    expected = password_of(username)
    return expected is not None and hmac.compare_digest(expected.encode(), password.encode())


# ── Passes ─────────────────────────────────────────────────────────────────

def scrambled(username: str, token: str) -> str:
    return hmac.new((password_of(username) or "").encode(), token.encode(), hashlib.sha256).hexdigest()


def in_date(passes) -> list[dict]:
    now = pd.Timestamp.now(tz="UTC")
    return [p for p in passes or [] if pd.Timestamp(p["until"]) > now]


def remember(username: str, passes):
    """Make a pass for this browser. The browser only gets it if the account has its copy."""
    token = f"{username}:{secrets.token_urlsafe(32)}"
    new = {"pass": scrambled(username, token), "until": (pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=DAYS)).isoformat()}
    if store.save_user(username, PASSES, [*in_date(passes), new][-MOST_DEVICES:]):
        S.update(remember_job={"job": "write", "token": token}, remember_pass=new["pass"])
    else:
        S["remember_note"] = "You're signed in, but this browser couldn't be remembered. You'll need to sign in again next time."


def recall(token: str):
    """Sign in with the pass this browser kept, if it's still good."""
    username = token.rpartition(":")[0]
    if password_of(username) is None:
        S["remember_job"] = {"job": "clear"}
        return
    data = store.load_user(username)
    if data is None:                                         # keep the pass, because it's probably fine
        S["remember_note"] = DOWN
        return
    mine = scrambled(username, token)
    if any(hmac.compare_digest(p["pass"], mine) for p in in_date(data.get(PASSES))):
        let_in(username, data)
        S["remember_pass"] = mine
    else:
        S["remember_job"] = {"job": "clear"}


# ── The script in the browser ──────────────────────────────────────────────

SCRIPT = """
const KEY = 'macro-terminal-pass';
const show = (on) => {
  document.getElementById('signing-back-in')?.remove();
  if (!on) return;
  const style = document.createElement('style');
  style.id = 'signing-back-in';
  style.textContent = '.st-key-welcome { visibility: hidden; }';
  document.head.appendChild(style);
  setTimeout(() => style.remove(), 10000);
};
let again;
export default function ({ data, setTriggerValue }) {
  let token = '';
  try {
    if (data.job === 'read') token = localStorage.getItem(KEY) || '';
    if (data.job === 'write') localStorage.setItem(KEY, data.token);
    if (data.job === 'clear') localStorage.removeItem(KEY);
  } catch (e) {}
  show(data.job === 'read' && token);
  clearInterval(again);
  if (data.job === 'rest') return;
  const reply = () => setTriggerValue('reply', JSON.stringify({ job: data.job, token }));
  reply();
  let tries = 0;                                  // an answer can get lost while the app is starting, so say it again until there's a new job
  again = setInterval(() => (++tries > 5 ? clearInterval(again) : reply()), 3000);
}
"""
_browser = st.components.v2.component("remember_me", js=SCRIPT)


def heard():
    """The browser has done its job. This runs before the page is drawn."""
    try:
        reply = json.loads(S["remember_me"]["reply"])
        job, token = str(reply["job"]), str(reply["token"])[:300]
    except Exception:
        return
    if job != waiting()["job"]:                              # an old answer
        return
    S["remember_read"] = True
    S.pop("remember_job", None)
    if job == "read" and token and not S.get("username"):
        recall(token)


def waiting() -> dict:
    """What the browser has to do next. It starts by looking for a pass."""
    return S.get("remember_job") or {"job": "rest" if S.get("remember_read") else "read"}


def browser():
    """Has to be on every page, so a pass can be saved or cleared from anywhere."""
    _browser(key="remember_me", data=waiting(), on_reply_change=heard)
    if S.get("remember_note"):
        st.toast(S.pop("remember_note"), duration="long")


# ── Signing in and out ─────────────────────────────────────────────────────

def let_in(username: str, data: dict):
    S.update(username=username, tries=0, **{k: v for k, v in data.items() if k in SAVED})


def form():
    with st.form("sign_in", border=False, width=360):
        name = st.text_input("Username", autocomplete="username").strip().lower()
        password = st.text_input("Password", type="password", autocomplete="current-password")
        keep = st.checkbox("Remember me", help=f"Stay signed in on this device for {DAYS} days. Don't use it on a shared one.")
        if not st.form_submit_button("Sign in", type="primary", width="stretch"):
            return
        S["tries"] = S.get("tries", 0) + 1
        if S["tries"] > MOST_TRIES:
            st.error("Too many tries. Reload the page to start again.")
        elif not matches(name, password):
            st.error("That username and password don't match.")
        elif (data := store.load_user(name)) is None:
            st.error(DOWN)
        else:
            let_in(name, data)
            if keep:
                remember(name, data.get(PASSES))
            st.rerun()


def sign_out():
    """Out of this browser only. Any other device you're remembered on stays signed in."""
    username, mine = S["username"], S.get("remember_pass")
    data = store.load_user(username) if mine else None
    if data:
        store.save_user(username, PASSES, [p for p in in_date(data.get(PASSES)) if p["pass"] != mine])
    S.clear()
    S.update(remember_read=True, remember_job={"job": "clear"})
    st.rerun()


# ── Phone alerts ───────────────────────────────────────────────────────────

def _switch(value: dict | None):
    if store.save_user(S["username"], "alerts", value):
        S["alerts"] = value
        st.rerun()
    st.error("That didn't save, so nothing has changed. Try again in a minute.")


def phone_alerts():
    """Turn them on or off. scripts/send_alerts.py does the checking."""
    ui.section("Phone alerts", "One message in the morning if something changed in your trading account. Nothing if it didn't")
    if not S.get("alerts"):
        ui.read("You'd hear when the momentum has gone on a trade you're in, when the rule or your take profit closes one, and when there's a new signal in your markets.")
        if st.button("Turn on phone alerts", type="primary"):
            _switch({"channel": notify.new_channel()})
        return
    channel = S["alerts"]["channel"]
    st.markdown("1. Install **ntfy** from the [App Store](https://apps.apple.com/app/ntfy/id1625396347) or [Google Play](https://play.google.com/store/apps/details?id=io.heckel.ntfy). "
                "Allow notifications when it asks.\n2. In ntfy, tap **+** and paste in this channel name:")
    st.code(channel, language=None)
    st.markdown("3. Send yourself a test.")
    a, b = st.columns(2)
    if a.button("Send a test", type="primary", width="stretch"):
        if notify.send(channel, "It works", "This is what an alert looks like. Tap it to open your trading account."):
            st.success("Sent. It should reach your phone in a few seconds.")
        else:
            st.error("That didn't send. Try again in a minute.")
    if b.button("Turn off", width="stretch"):
        _switch(None)
    checked = (S.get("alerts_state") or {}).get("checked")
    ui.source((f"Last check: {pd.Timestamp(checked).tz_convert('Europe/London'):%d %B %Y at %H:%M}, UK time, as of when you signed in. " if checked
               else "The overnight check hasn't run on your account yet. ")
              + "It runs overnight from Monday to Friday on that day's closing prices, and any message arrives at about 7am UK time, or later if GitHub is running behind. Anyone with the channel name can read your alerts, so keep it to yourself.")


def outside() -> bool:
    """Whether to show the welcome screen instead of the app."""
    return not S.get("username") and not S.get("guest")


def welcome():
    with st.container(key="welcome"):
        ui.page("Macro Finance Terminal")
        ui.read("Sign in to pick up where you left off, or have a look round as a guest.")
        form()
        if st.button("Continue as guest", width=360):
            S["guest"] = True
            st.rerun()
        ui.source("Guests can use nearly everything, but nothing is saved once the page closes. You can sign in later from the menu.")
