"""Messages to your phone through ntfy.sh, a free service. Anyone who knows a channel's name can read it, so the name is long and random,
and it's never printed or put in an address."""
from __future__ import annotations

import secrets

import pandas as pd
import requests

SERVICE = "https://ntfy.sh"
WAKE, SLEEP = 7, 22            # hours in the UK
APP = "https://macro-finance-terminal.streamlit.app/trading-account"


def new_channel() -> str:
    return "macro-" + secrets.token_hex(12)


def morning(now: pd.Timestamp) -> pd.Timestamp | None:
    """7am in the UK, if it's still night there. None if it's already day, so a late one goes straight away."""
    uk = now.tz_convert("Europe/London")
    if WAKE <= uk.hour < SLEEP:
        return None
    day = uk.normalize() + pd.Timedelta(days=1 if uk.hour >= SLEEP else 0)
    return pd.Timestamp(day.date()).replace(hour=WAKE).tz_localize("Europe/London")


def send(channel: str, title: str, text: str, link: str = APP, at: pd.Timestamp | None = None) -> bool:
    """True if it was accepted. at is when it should arrive, if that isn't now."""
    later = {"delay": str(int(at.timestamp()))} if at is not None else {}
    try:
        r = requests.post(SERVICE, json={"topic": channel, "title": title, "message": text, "click": link} | later, timeout=20)
        return r.status_code == 200
    except requests.RequestException:
        return False
