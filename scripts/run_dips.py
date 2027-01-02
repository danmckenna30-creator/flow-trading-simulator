"""Run the test of dips with the trend, and store the answer for the app.

    python scripts/run_dips.py ~/dips_data first
    python scripts/run_dips.py ~/dips_data locked

The locked years only open if the first years passed, and only once.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import dips  # noqa: E402
from terminal import feeds  # noqa: E402

WHERE = feeds.DATA / "dips_test.json"


def wildness(t: dict, w: dict) -> np.ndarray:
    """Whether the market's last month was wilder than the middle week of these years."""
    market = np.log(t["close"]).diff().where(t["allowed"]).mean(axis=1).rolling(21).std().reindex(w["day"]).to_numpy()
    return market > np.nanmedian(market)


def measure(t: dict) -> dict:
    w = dips.table(t)
    joined, plain = dips.test(w, True), dips.test(w, False)
    out = {"joined": joined, "plain": plain, "passed": dips.passed(joined, plain), "from": str(w["day"][0].date()), "to": str(w["day"][-1].date()), "weeks": len(w["day"]),
           "companies": float(w["ok"].sum(axis=1).mean()), "info": {}}
    wild, year = wildness(t, w)[:, None], w["day"].year.to_numpy()
    for name, j in (("joined", True), ("plain", False)):
        side = dips.sides(w, j)
        cut = {"buys": np.where(side > 0, side, 0), "sells": np.where(side < 0, side, 0), "big": np.where(w["big"], side, 0), "smaller": np.where(w["big"], 0, side), "wild": np.where(wild, side, 0),
               "calm": np.where(wild, 0, side), "with news": dips.sides(w, j, quiet=False)}
        short = lambda s, **how: {k: v for k, v in dips.summary(w, s, **how).items() if k in ("trades", "total", "sharpe", "fall", "average")}
        out["info"][name] = {"before costs": short(side, costs=0.0), "spread bettor": short(side, holding=.034)} | {k: short(s) | {"before": dips.summary(w, s, costs=0.0)["average"]} for k, s in cut.items()}
        out["info"][name]["years"] = {str(y): float(dips.weekly(w, side)[year == y].sum()) for y in np.unique(year)}
    return out


def main(folder: Path, years: str):
    stored = json.loads(WHERE.read_text()) if WHERE.exists() else {}
    if years in stored:
        sys.exit("These years have already been run. They only get one go.")
    if years == "locked" and not stored.get("first", {}).get("passed"):
        sys.exit("The locked years stay shut, because the first years didn't pass.")
    stored[years] = measure(pd.read_pickle(folder / f"{years}.pkl"))
    WHERE.write_text(json.dumps(stored, indent=1) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), sys.argv[2])
