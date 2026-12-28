"""Macro Finance Terminal. Run with: streamlit run dashboard.py"""
from pathlib import Path

import streamlit as st

import fresh_code
import fresh_pages

ROOT = Path(__file__).resolve().parent
fresh_pages.refresh(ROOT)
for folder in ("terminal", "algo_lab"):
    fresh_code.refresh(folder, ROOT / folder)

from terminal import account, ui  # noqa: E402  (has to come after the refresh)

st.set_page_config(page_title="Macro Finance Terminal", layout="wide")
ui.style()

signed_in = bool(st.session_state.get("username"))
pages = [
    st.Page("views/overview.py", title="Overview", default=True),
    st.Page("views/trading.py", title="Trading account", url_path="trading-account"),
    st.Page("views/rates.py", title="Rates"),
    st.Page("views/risk.py", title="Risk"),
    st.Page("views/commodities.py", title="Commodities"),
    st.Page("views/equities.py", title="Equities"),
    st.Page("views/flow.py", title="Flow simulator", url_path="flow"),
    st.Page("views/flow_lab.py", title="Flow lab", url_path="flow-lab"),
    st.Page("views/lab.py", title="Algo lab", url_path="algo-lab"),
    st.Page("views/judge.py", title="Crowd game", url_path="crowd-game"),
    st.Page("views/simple.py", title="You vs the rule", url_path="rule-game"),
    st.Page("views/trend.py", title="Trend algo", url_path="trend"),
    st.Page("views/levels.py", title="Levels", url_path="levels"),
    st.Page("views/auctions.py", title="Auctions", url_path="auctions"),
    st.Page("views/momentum.py", title="Momentum", url_path="momentum"),
    st.Page("views/crowd.py", title="Crowd", url_path="crowd"),
    st.Page("views/ideas.py", title="Trade ideas", url_path="ideas"),
]
if signed_in:
    pages += [st.Page("views/events.py", title="Data releases", url_path="events"),
              st.Page("views/interview.py", title="Interview practice", url_path="interview")]
pages.append(st.Page("views/account.py", title="Account" if signed_in else "Sign in", url_path="account"))

outside = account.outside()
page = st.navigation(pages, position="hidden" if outside else "top")
account.browser()                                            # after the navigation, or its answer can arrive before the page is known and get lost
if outside:
    account.welcome()                                        # the page isn't run, but its address is kept, so they land on the one they asked for
else:
    page.run()
