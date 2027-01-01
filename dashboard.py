"""Macro Finance Terminal. Run with: streamlit run dashboard.py"""
from pathlib import Path

import streamlit as st

import fresh_code
import fresh_pages

ROOT = Path(__file__).resolve().parent
fresh_pages.refresh(ROOT)
for folder in ("terminal", "algo_lab"):
    fresh_code.refresh(folder, ROOT / folder)

from algo_lab import finished  # noqa: E402  (these have to come after the refresh)
from terminal import account, ui  # noqa: E402

st.set_page_config(page_title="Macro Finance Terminal", layout="wide")
ui.style()

signed_in = bool(st.session_state.get("username"))
experiments = finished.experiments()
pages = {
    "": [
        st.Page("views/overview.py", title="Overview", default=True),
        st.Page("views/trading.py", title="Trading account", url_path="trading-account"),
        st.Page("views/account.py", title="Account" if signed_in else "Sign in", url_path="account"),
    ],
    "Markets": [
        st.Page("views/rates.py", title="Rates"),
        st.Page("views/commodities.py", title="Commodities"),
        st.Page("views/equities.py", title="Equities"),
        st.Page("views/risk.py", title="Risk"),
        st.Page("views/compare.py", title="Compare"),
        st.Page("views/market.py", title="Market", url_path="market", visibility="hidden"),       # opened by tapping a market in a table
        st.Page("views/rate.py", title="Yield", url_path="rate", visibility="hidden"),
    ],
    "Rates desk": [
        st.Page("views/flow.py", title="Flow simulator", url_path="flow"),
        st.Page("views/flow_lab.py", title="Flow lab", url_path="flow-lab"),
    ],
    "Algos": [
        st.Page("views/simple.py", title="You vs the rule", url_path="rule-game"),
        st.Page("views/judge.py", title="Crowd game", url_path="crowd-game"),
        st.Page("views/lab.py", title="Algo lab", url_path="algo-lab"),
        st.Page("views/finished.py", title="Finished experiments", url_path="finished"),
        # Not in the menu, but their old addresses still work, and Finished experiments opens them
        *(st.Page(f"views/{e.page}", title=e.name, url_path=e.path, visibility="hidden") for e in experiments),
    ],
    "Practice": [
        st.Page("views/ideas.py", title="Trade ideas", url_path="ideas"),
        *([st.Page("views/events.py", title="Data releases", url_path="events"),
           st.Page("views/interview.py", title="Interview practice", url_path="interview")] if signed_in else []),
    ],
}

outside = account.outside()
page = st.navigation(pages, position="hidden" if outside else "top")
account.browser()                                            # after the navigation, or its answer can arrive before the page is known and get lost
if outside:
    account.welcome()                                        # the page isn't run, but its address is kept, so they land on the one they asked for
else:
    if page.url_path in {e.path for e in experiments}:
        st.page_link("views/finished.py", label="Finished experiments", icon=":material/arrow_back:")
    if page.url_path in ("market", "rate"):                   # back to the page they tapped it on
        back = next((p for group in pages.values() for p in group if p.url_path == st.session_state.get("came_from")), pages[""][0])
        st.page_link(back, label=f"Back to {back.title}", icon=":material/arrow_back:")
    else:
        st.session_state["came_from"] = page.url_path
    page.run()
