import json

import streamlit as st

from algo_lab import finished
from terminal import feeds, ui

done = finished.experiments()
passed = sum(e.passed for e in done)
ui.page("Finished experiments", f"{len(done)} ideas, {passed} passed")
ui.read("Trading ideas we tested properly and what they taught us. Every pass mark was written down before the test was run. "
        + ("None of them got through." if not passed else f"{passed} got through."))

for e in done:
    with st.container(key=f"finished_{e.path}"):
        ui.section(e.name, e.asked)
        ui.result("Passed." if e.passed else "Failed.", e.found, "up" if e.passed else "down")
        ui.read(e.learned)
        if e.tracking:
            ui.source(e.tracking)
        if st.button("See the full test", key=f"open_{e.path}"):
            st.switch_page(f"views/{e.page}")

rule = json.loads((feeds.DATA / "simple_test.json").read_text())["build"]
ui.section("Not finished: the momentum rule", "The one in your trading account and You vs the rule")
ui.read(f"It missed a pass mark too. It beat {rule['beats']:.0%} of random versions, which is enough, but there was still a {rule['chance_of_nothing']:.0%} chance its profit wasn't real, "
        "and that had to be under 5%. The trading account is its next test, on prices nobody has seen yet.")
