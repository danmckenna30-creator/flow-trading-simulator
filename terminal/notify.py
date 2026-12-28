"""Messages to your phone through ntfy.sh, a free service. Anyone who knows a channel's name can read it, so the name is long and random,
and it's never printed or put in an address."""
from __future__ import annotations

import secrets

import requests

SERVICE = "https://ntfy.sh"
APP = "https://macro-finance-terminal.streamlit.app/trading-account"


def new_channel() -> str:
    return "macro-" + secrets.token_hex(12)


def send(channel: str, title: str, text: str, link: str = APP) -> bool:
    """True if it was accepted."""
    try:
        r = requests.post(SERVICE, json={"topic": channel, "title": title, "message": text, "click": link}, timeout=20)
        return r.status_code == 200
    except requests.RequestException:
        return False
