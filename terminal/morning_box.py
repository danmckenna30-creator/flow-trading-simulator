"""The morning brief and the podcasts on the page. The brief only shows when you're signed in."""
from __future__ import annotations

import logging
import threading
from html import escape

import pandas as pd
import streamlit as st

from . import ai, live, morning, podcasts, store, ui

log = logging.getLogger(__name__)
S = st.session_state


def clock() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


@st.cache_resource(show_spinner=False)
def _job() -> dict:
    """One for the whole app, so two open tabs can't both pay for a brief."""
    return {"lock": threading.Lock(), "running": False, "error": "", "day": None}


def signed_in() -> bool:
    return bool(S.get("username"))


def brief() -> dict | None:
    return store.load_morning() if signed_in() else None


def _work(day: pd.Timestamp, key: str, model: str, service: str):
    job = _job()
    try:
        made = morning.write(day, key, model, service)
        job["error"] = "" if store.save_morning(made) else "The brief was written but didn't save, so it can't be shown."
    except morning.Failed as e:
        job["error"] = str(e)
    except Exception as e:                              # the type only: messages can contain request details
        log.warning("Morning brief failed: %s", type(e).__name__)
        job["error"] = "Something went wrong writing the brief."
    finally:
        job["running"] = False


def start():
    """Write it in the background, so the rest of the page keeps working. The try is counted first, so a crash can't run up a bill."""
    job, day = _job(), morning.edition(clock())
    with job["lock"]:
        if job["running"]:
            return
        tries = store.morning_tries(day)
        if tries is None or tries >= morning.TRIES or not store.count_morning_try(day):
            job["error"] = job["error"] or ("That's both of today's tries used. It starts again tomorrow." if tries is not None and tries >= morning.TRIES else "Couldn't reach your Google Sheet, so nothing was written.")
            return
        job.update(running=True, error="", day=day)
    service, key = ai.service()
    model = ai._secret("CLAUDE_BRIEF_MODEL" if service == "claude" else "OPENAI_BRIEF_MODEL")
    threading.Thread(target=_work, args=(day, key, model, service), daemon=True).start()


@st.fragment(run_every="4s")
def _waiting():
    if _job()["running"]:
        ui.source("Searching the news and writing today's brief. It usually takes a minute or two, and you can carry on using the app.")
    else:
        st.rerun()


def show():
    """The brief for whoever's signed in. Nobody else sees any of it, or can start one."""
    if not signed_in():
        return
    now, job, saved = clock(), _job(), brief()
    day = morning.edition(now)
    if job["day"] != day and not job["running"]:                 # yesterday's problem doesn't stop today's brief
        job.update(error="", day=day)
    if morning.is_due(now, saved) and not job["running"] and not job["error"] and ai.ready() and store.available() and store.morning_tries(day) == 0:
        start()
    title = f"Morning brief, {pd.Timestamp(saved['day']):%A} {pd.Timestamp(saved['day']).day} {pd.Timestamp(saved['day']):%B}" if saved else "Morning brief"
    ui.section(title, "Written by AI from a news search. Only shown when signed in")
    if not (ai.ready() and store.available()):
        ui.source("This needs a Claude API key and the Google Sheet.")
        return
    if job["running"]:
        _waiting()
    elif job["error"]:
        st.warning(job["error"])
    if saved:
        cards(saved["stories"])
        if not saved["stories"]:
            ui.source("Nothing passed the checks, so there's nothing to show.")
        made = pd.Timestamp(saved["made"]).tz_convert("Europe/London")
        ui.source(f"Made at {made:%H:%M} by {'Claude' if saved['model'].startswith('claude') else 'OpenAI'} for about {saved['cost'] * 100:.0f} US cents. Open the link before you rely on a number, because AI can get details wrong."
                  + (f" {saved['dropped']} left out for having no good link or being old." if saved.get("dropped") else ""))
    elif not job["running"] and not job["error"] and not morning.is_due(now, saved):
        ui.source("The first one is written when you open this page after 7:30am on a weekday.")
    unfinished = morning.is_due(now, saved) and not job["running"]        # the app restarted halfway, or it failed
    if unfinished and not job["error"]:
        ui.source("Today's brief didn't finish.")
    today = day == now.tz_convert("Europe/London").tz_localize(None).normalize()
    if today and not job["running"] and store.tries_seen(day) < morning.TRIES:
        if st.button("Try again" if unfinished or job["error"] else "Write it again", key="morning_again", help="Two a day at most, to keep the cost down."):
            job["error"] = ""
            start()
            st.rerun()


def cards(stories: list[dict]):
    rows = ""
    for s in stories:
        tags = ", ".join([x for x in (s["subject"], *s["markets"]) if x])
        rows += (f"<div class='headline'><b>{escape(s['headline'])}</b><div>{escape(s['what'])}</div><div class='why'>{escape(s['why'])}</div>"
                 f"<div class='meta'><a class='from' href='{escape(s['url'], quote=True)}' target='_blank' rel='noopener noreferrer'>{escape(s['source'])}</a> · {escape(tags)}</div></div>")
    ui.html(rows)


def listen():
    """The newest podcast episodes, for everyone."""
    ui.section("Podcasts", "Latest episodes, on Spotify")
    got, rows = live.podcasts(), ""
    for show in podcasts.SHOWS:
        e = got.get(show["name"])
        when = f"{e['at'].tz_convert('Europe/London'):%a %d %b}" + (f", {e['minutes']} min" if e["minutes"] else "") if e else show["about"]
        rows += (f"<div class='headline'><b>{escape(show['name'])}</b><div class='meta'>{escape(when)}</div>"
                 + (f"<div>{escape(e['title'])}</div><div class='why'>{escape(e['notes'])}</div>" if e else "<div class='why'>The latest episode isn't loading.</div>")
                 + f"<div class='meta'><a class='from' href='{escape(show['spotify'], quote=True)}' target='_blank' rel='noopener noreferrer'>Listen on Spotify</a></div></div>")
    ui.html(rows)
    ui.source("Titles and notes are from each podcast's own feed. The link opens the show, with the newest episode at the top.")
