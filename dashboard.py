"""Macro Finance Terminal. Run with: streamlit run dashboard.py"""
import hmac

import streamlit as st

from terminal import store, ui

st.set_page_config(page_title="Macro Finance Terminal", layout="wide", initial_sidebar_state="auto")
ui.style()


def sign_in(username: str, password: str) -> bool:
    try:
        expected = st.secrets["users"][username]
    except Exception:
        return False
    return hmac.compare_digest(str(expected), password)


def account():
    """Sign-in lives at the bottom of the sidebar. Guests can use everything public."""
    user = st.session_state.get("username")
    if user:
        st.caption(f"Signed in as {user}. Ideas and scores are saved.")
        if st.button("Sign out"):
            st.session_state.clear()
            st.rerun()
        return
    with st.expander("Sign in"):
        with st.form("sign_in", border=False):
            name = st.text_input("Username").strip().lower()
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in"):
                tries = st.session_state.get("tries", 0) + 1
                st.session_state["tries"] = tries
                if tries > 5:
                    st.error("Too many tries. Reload the page to start again.")
                elif sign_in(name, password):
                    st.session_state.update(username=name, tries=0, **{
                        k: v for k, v in store.load_user(name).items() if k in ("trade_ideas", "prep_scores")})
                    st.rerun()
                else:
                    st.error("That username and password don't match.")


pages = {
    "Markets": [
        st.Page("views/overview.py", title="Overview", default=True),
        st.Page("views/rates.py", title="Rates"),
        st.Page("views/risk.py", title="Risk"),
        st.Page("views/commodities.py", title="Commodities"),
        st.Page("views/equities.py", title="Equities"),
    ],
    "Trading": [
        st.Page("views/flow.py", title="Flow simulator", url_path="flow"),
        st.Page("views/ideas.py", title="Trade ideas", url_path="ideas"),
    ],
}
if st.session_state.get("username"):
    pages["Practice"] = [
        st.Page("views/events.py", title="Data releases", url_path="events"),
        st.Page("views/interview.py", title="Interview practice", url_path="interview"),
    ]

page = st.navigation(pages)
with st.sidebar:
    account()
page.run()
