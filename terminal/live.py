"""Cached versions of the feeds, shared by every page and visitor."""
import time
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from . import feeds
from .config import SECTORS


@st.cache_data(ttl=600, show_spinner=False)
def _prices():
    return feeds.price_history()


@st.cache_data(ttl=3600, show_spinner=False)
def _rates():
    with ThreadPoolExecutor(3) as pool:
        us, sonia, latest = pool.submit(feeds.us_curve), pool.submit(feeds.sonia), pool.submit(feeds.boe_latest)
        gilts, forwards = feeds.gilt_curve(latest.result()), feeds.sonia_forwards(latest.result())
        return {"us_curve": us.result(), "sonia": sonia.result(), "gilt_curve": gilts, "sonia_forwards": forwards,
                "at": time.time()}


def _fresh_rates():
    """Good data is kept for an hour. After a failed download, try again in two minutes."""
    r = _rates()
    failed = r["sonia_forwards"].empty or feeds.business_days_old(r["gilt_curve"]) > 10
    if failed and time.time() - r["at"] > 120:
        _rates.clear()
        r = _rates()
    return r


def prices():
    with st.spinner("Loading prices"):
        return _prices()


def rates():
    """Gilt and Treasury history, SONIA forwards and SONIA itself."""
    with st.spinner("Loading yields"):
        r = _fresh_rates()
    return r["gilt_curve"], r["us_curve"], r["sonia_forwards"], r["sonia"]


def everything():
    """Prices and rates together, fetched side by side on a cold start."""
    from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
    ctx = get_script_run_ctx()
    with st.spinner("Loading markets"), ThreadPoolExecutor(2, initializer=lambda: add_script_run_ctx(None, ctx)) as pool:
        a, b = pool.submit(_prices), pool.submit(_fresh_rates)
        (frame, source), r = a.result(), b.result()
    return frame, source, r["gilt_curve"], r["us_curve"], r["sonia_forwards"], r["sonia"]


@st.cache_data(ttl=1800, show_spinner="Loading sectors")
def sectors():
    frame = feeds.yahoo(list(SECTORS) + ["SPY", "RSP"], "2y")
    return frame.rename(columns=SECTORS)


@st.cache_data(ttl=600, show_spinner=False)
def bars(ticker: str, start: str):
    return feeds.yahoo_bars(ticker, start)


@st.cache_data(ttl=300, show_spinner=False)
def last_price(ticker: str):
    frame = feeds.yahoo([ticker], "5d")
    return None if frame.empty else float(frame.iloc[:, 0].dropna().iloc[-1])
