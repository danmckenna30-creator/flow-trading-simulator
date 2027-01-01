"""Every release on the calendar. Opened from Coming up on the front page."""
import json
from html import escape

import pandas as pd
import streamlit as st

from terminal import feeds, front_box, live, releases, ui

ui.page("Economic releases", "UK time")
now = front_box.clock()
country = st.segmented_control("Country", ["All", "US", "UK", "Euro area"], default="All", label_visibility="collapsed") or "All"
rows = releases.coming(live.release_dates(), now, 60)
rows = rows[[country in ("All", releases.BY_KEY[k].country) for k in rows["key"]]]
ui.section("The next two months")
if len(rows):
    ui.tap_table(*front_box.release_rows(rows, now), key="all_releases", left=("Day",))
else:
    ui.source("Nothing on the calendar.")
check = releases.checked()
on = pd.Timestamp(check["checked"])
ui.source(f"From the official calendars, last checked on {on.day} {on:%B %Y}."
          + (f" {' and '.join(check['no_answer'])} didn't answer, so those dates are the last ones we had." if check["no_answer"] else "") + " Dates can change, so check the source before you trade around one.")

ui.section("Also worth knowing", "No free calendar for these, so there are no dates")
others = [e for e in json.loads((feeds.DATA / "practice.json").read_text(encoding="utf-8"))["events"] if country in ("All", e["country"])]
PAGE = {"Brent Crude": "Brent crude", "Natural Gas": "Natural gas", "US 10Y": "US 10-year", "US 30Y": "US 30-year"}
ui.tappable("".join(f"<div class='headline'><b>{escape(e['name'])}</b><div class='meta'>{escape(e['when'])}</div><div>{escape(e['surprise'])}</div>"
                    f"{ui.tag_html([PAGE.get(a, a) for a in e['assets'] if ui.has_page(PAGE.get(a, a))])}</div>" for e in others) or "<div class='quiet'>Nothing else for this one.</div>", key="other_releases")
