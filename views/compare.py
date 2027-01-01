"""Any lines you like on one chart."""
import streamlit as st

from terminal import compare, compare_box, ui

S = st.session_state
ui.page("Compare", "Up to five lines")
asked = st.query_params.get("lines", "gold,us-real-yield")
if S.get("compare_asked") != asked:                                # they came from a link or another page, so start with its lines
    S["compare_lines"] = list(dict.fromkeys(compare.SLUGS[s] for s in asked.split(",") if s in compare.SLUGS))[:compare.MOST]
names = st.multiselect("Lines", compare.CHOICES, key="compare_lines", max_selections=compare.MOST, placeholder="Pick a market or a yield", label_visibility="collapsed")
by_name = {n: s for s, n in compare.SLUGS.items()}
S["compare_asked"] = ",".join(by_name[n] for n in names)
st.query_params["lines"] = S["compare_asked"]                      # so the address can be shared, and a refresh keeps them
span = st.segmented_control("Time frame", compare_box.SPANS, default="1Y", key="market_span_compare", label_visibility="collapsed", required=True, width="stretch") or "1Y"
if names:
    compare_box.draw(names, span, key="compare", height=380)
else:
    ui.read("Pick two or more to see them on one chart.")
