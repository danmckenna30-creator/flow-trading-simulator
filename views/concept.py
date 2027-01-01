"""One lesson. Opened from Concepts."""
import streamlit as st

from terminal import learn_box, lessons

x = lessons.BY_SLUG.get(st.query_params.get("name", ""), lessons.LESSONS[0])
st.query_params["name"] = x.slug                                   # so the address can be shared, and a refresh stays here
learn_box.lesson(x)
