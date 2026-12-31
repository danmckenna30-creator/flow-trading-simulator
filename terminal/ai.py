"""AI calls, with limits so a public app cannot run up the bill."""
from __future__ import annotations

import json
import logging
import os
from datetime import date

import streamlit as st

log = logging.getLogger(__name__)
GUEST_LIMIT, MEMBER_LIMIT, DAILY_LIMIT = 10, 60, 300
THINKING = 3_000                                 # Claude's thinking counts towards the length limit, so it gets room on top


class Unavailable(Exception):
    """Raised with a message that is fine to show on screen."""


def _secret(name: str, default: str = "") -> str:
    try:
        return st.secrets.get(name) or os.environ.get(name, default)
    except Exception:
        return os.environ.get(name, default)


def service() -> tuple[str, str]:
    """Which AI to use, and its key. Claude if there's a Claude key, otherwise OpenAI."""
    for name, secret in (("claude", "ANTHROPIC_API_KEY"), ("openai", "OPENAI_API_KEY")):
        if key := _secret(secret):
            return name, key
    return "", ""


def ready() -> bool:
    return bool(service()[1])


@st.cache_resource(show_spinner=False)
def _usage() -> dict:
    return {"day": date.today(), "calls": 0}  # shared by every visitor


def _spend():
    usage = _usage()
    if usage["day"] != date.today():
        usage.update(day=date.today(), calls=0)
    mine = st.session_state.get("ai_calls", 0)
    limit = MEMBER_LIMIT if st.session_state.get("username") else GUEST_LIMIT
    if mine >= limit:
        raise Unavailable(f"You've used all {limit} AI requests for this visit.")
    if usage["calls"] >= DAILY_LIMIT:
        raise Unavailable("The app has reached its AI limit for today. It resets at midnight.")
    st.session_state["ai_calls"] = mine + 1
    usage["calls"] += 1


def ask(prompt: str, max_tokens: int = 500, as_json: bool = False, counted: bool = True):
    if not ready():
        raise Unavailable("AI commentary is switched off here because no AI key is set.")
    if counted:
        _spend()
    name, key = service()
    try:
        text = (_claude if name == "claude" else _openai)(prompt, key, max_tokens, as_json).strip()
        return json.loads(text[text.index("{"):text.rindex("}") + 1]) if as_json else text
    except Exception as e:
        log.warning("AI call failed: %s", type(e).__name__)
        raise Unavailable("The AI service didn't respond. Try again in a minute.") from None


def _claude(prompt: str, key: str, max_tokens: int, as_json: bool) -> str:
    from anthropic import Anthropic
    if as_json:
        prompt += "\nReply with the JSON object and nothing else."
    reply = Anthropic(api_key=key, timeout=60).messages.create(
        model=_secret("CLAUDE_MODEL", "claude-haiku-5-5"), max_tokens=max_tokens + THINKING, output_config={"effort": "low"}, messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in reply.content if b.type == "text")


def _openai(prompt: str, key: str, max_tokens: int, as_json: bool) -> str:
    """Only used until a Claude key is added."""
    from openai import OpenAI
    extra = {"response_format": {"type": "json_object"}} if as_json else {}
    reply = OpenAI(api_key=key, timeout=40).chat.completions.create(
        model=_secret("OPENAI_MODEL", "gpt-4o-mini"), temperature=0.3, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}], **extra)
    return reply.choices[0].message.content or ""
