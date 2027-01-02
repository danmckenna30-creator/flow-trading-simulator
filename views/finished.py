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

final = json.loads((feeds.DATA / "final_test.json").read_text())["old"]
ui.section("The momentum rule itself", "The one in your trading account and You vs the rule")
ui.read(f"It failed its final test too. On 48 markets from 2015 to 2026 it lost £{abs(final['total']):,.0f} at £1,000 a trade, and beat {final['beats']:.0%} of random versions when it needed 95%. "
        "So use your trading account to practise, and don't expect the rule to make money.")
