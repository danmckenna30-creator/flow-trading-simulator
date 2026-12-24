"""Pick the past cases for the crowd game. They're all from 2010 to 2019, so nothing sealed is used.

    python scripts/make_cases.py tables.pkl names.json

Prices are turned into an index that starts each case at 100, and names are only shown after you've made the call.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import crowd, judge  # noqa: E402
from scripts.run_crowd import signal  # noqa: E402
from terminal import feeds  # noqa: E402

CASES = 300


def tidy(name: str) -> str:
    """The SEC adds the state to some names, like "MP Materials Corp. / DE"."""
    return re.sub(r"\s*/\s*[A-Z]{2,3}\s*/?\s*$", "", name)


def case(data: dict, other: np.ndarray, multiple: np.ndarray, day: int, k: int, after: int) -> dict:
    """One crowd: the price, similar shares and the crowd, for the days around it. The day it was spotted is 100."""
    cut = slice(day - judge.BEFORE, day + after + 1)
    price = data["close"].iloc[:, k].ffill().to_numpy()
    line = lambda x: [round(float(v), 2) for v in x[cut] / x[day] * 100]
    return {"day": str(data["close"].index[day].date()), "size": data["size"].iat[day, k], "sector": data["sector"].iloc[k],
            "price": line(price), "similar": line(other[:, k]),
            "crowd": [round(float(v), 1) for v in np.nan_to_num(multiple[day - judge.BEFORE: day + 1, k])]}


def lines(data: dict) -> tuple[np.ndarray, np.ndarray]:
    """Similar shares as an index, and each day's off-exchange trading as a multiple of the eight weeks before."""
    r = data["close"].pct_change(fill_method=None)
    other = (1 + crowd.similar(r, data["sector"], data["allowed"]).fillna(0)).cumprod().to_numpy()
    return other, (data["off"] / data["off"].rolling(crowd.USUAL, min_periods=30).median().shift(1)).to_numpy()


def main(tables: str, names: str):
    data, name = pd.read_pickle(tables), json.loads(Path(names).read_text())
    keep = data["close"].index <= crowd.EARLY_END
    data = {k: v[keep] if isinstance(v, pd.DataFrame) else v for k, v in data.items()}
    s = signal(data, **judge.SIGNAL)
    other, multiple = lines(data)
    found = [(d, k) for d, k in crowd.starts(s["big"] & s["quiet"] & s["crowd"], data["allowed"])
             if d >= judge.BEFORE + crowd.USUAL and d + 1 + crowd.LONGEST < len(data["close"]) and data["close"].iloc[d - judge.BEFORE: d + 1, k].notna().all()]
    pick = np.random.default_rng(24).choice(len(found), CASES, replace=False)          # in a random order, the same for everyone
    out = []
    for n in pick:
        day, k = found[n]
        ticker = data["close"].columns[k]
        c = case(data, other, multiple, day, k, 1 + judge.AHEAD)
        start, end = judge.BEFORE + 1, judge.BEFORE + 1 + judge.AHEAD                   # in at the next close, out a month later
        gain = lambda x: x[end] / x[start] - 1
        out.append(c | {"ticker": ticker, "name": tidy(name.get(ticker, ticker)), "result": round((gain(c["price"]) - gain(c["similar"])) * 100, 2)})
    (feeds.DATA / "crowd_cases.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(len(found), "found,", len(out), "picked, share that beat similar ones", np.mean([c["result"] > 0 for c in out]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
