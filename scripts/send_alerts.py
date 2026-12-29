"""Check every trading account that has phone alerts on, and send a message if something changed. Runs each weekday night on GitHub, and the message arrives at 7am in the UK.

    python scripts/send_alerts.py

Needs the Google Sheet key in GCP_SERVICE_ACCOUNT_JSON. The log can be public, so nothing about anyone's account is ever printed.
"""
import copy
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import alerts, paper  # noqa: E402
from terminal import live, notify, store  # noqa: E402

ENOUGH, WAIT = 0.8, 60         # of the markets have to load, or it waits this many seconds and has another go


def prices(account: dict, now: pd.Timestamp) -> dict:
    wanted = paper.tickers(account)
    found = live.paper_markets(wanted, now)
    if len(found) < ENOUGH * len(wanted):
        time.sleep(WAIT)
        live.st.cache_data.clear()
        found = live.paper_markets(wanted, now)
    if len(found) < ENOUGH * len(wanted):
        raise RuntimeError("too few prices")
    return found


def one(name: str, data: dict, now: pd.Timestamp) -> bool:
    """Returns whether a message went. What was seen is only saved after it's gone, so a failed one is tried again tomorrow."""
    account = copy.deepcopy(data["paper"])
    markets = prices(account, now)
    says, state = alerts.check(markets, account, data.get("alerts_state"), now)
    if says:
        market = says[0]["market"] if len(says) == 1 else None
        link = notify.APP + (f"?market={quote(paper.tickers(account)[market], safe='')}" if market else "")
        if not notify.send(data["alerts"]["channel"], *alerts.message(says), link, notify.morning(now) if os.environ.get("GITHUB_EVENT_NAME") == "schedule" else None):
            raise RuntimeError("not sent")
    if not store.save_user(name, "alerts_state", state | {"checked": now.isoformat()}):
        raise RuntimeError("not saved")
    return bool(says)


def main() -> int:
    if not os.environ.get("GCP_SERVICE_ACCOUNT_JSON"):
        print("The Google Sheet key isn't set up yet, so there's nothing to check.")
        return 0
    if not store.available():
        print("The Google Sheet key is there, but it can't be read. Copy it again.")
        return 1
    users = store.every_user()
    if users is None:
        print("The Google Sheet didn't open.")
        return 1
    on = {n: d for n, d in users.items() if d.get("alerts") and paper.locked(d.get("paper"))}
    sent = failed = 0
    for name, data in on.items():
        try:
            sent += one(name, data, pd.Timestamp.now(tz="UTC"))
        except Exception as e:                       # the type only, because the log can be public
            failed += 1
            print(f"One check failed ({type(e).__name__}).")
    print(f"Accounts checked: {len(on)}. Messages sent: {sent}. Failed: {failed}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
