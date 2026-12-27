import hmac

import streamlit as st

from terminal import store, ui

S = st.session_state


def matches(username: str, password: str) -> bool:
    try:
        expected = st.secrets["users"][username]
    except Exception:
        return False
    return hmac.compare_digest(str(expected), password)


if S.get("username"):
    ui.page("Account")
    ui.read(f"Signed in as {S['username']}. Your trade ideas, crowd calls, rule calls, trading account, lab ideas, running versions and practice scores are saved.")
    if st.button("Sign out"):
        S.clear()
        st.rerun()
else:
    ui.page("Sign in")
    ui.read("Everything here works without signing in. An account saves trade ideas and opens the practice pages.")
    with st.form("sign_in", border=False, width=360):
        name = st.text_input("Username").strip().lower()
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            S["tries"] = S.get("tries", 0) + 1
            if S["tries"] > 5:
                st.error("Too many tries. Reload the page to start again.")
            elif matches(name, password):
                S.update(username=name, tries=0, **{
                    k: v for k, v in store.load_user(name).items() if k in ("trade_ideas", "prep_scores", "crowd_calls", "live_calls", "rule_calls", "paper", "paper_past", "rule_settings", "rule_tries", "lab_log", "adapt_log", "running")})
                st.rerun()
            else:
                st.error("That username and password don't match.")
