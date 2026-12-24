"""Test riding the crowd on one stretch of years, and store the answer for the app.

    python scripts/run_crowd.py early tables.pkl

tables.pkl is made by scripts/collect_crowd.py. It isn't kept in the repo, only the results are.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import crowd  # noqa: E402
from terminal import feeds  # noqa: E402


def rides(data: dict, fire: pd.DataFrame, until: pd.Timestamp) -> pd.DataFrame:
    """Every ride that starts and finishes by a date, with the profit from each way of getting off."""
    keep = data["close"].index <= until
    close = data["close"][keep]
    days, shares = close.index, close.columns
    r = close.pct_change(fill_method=None)
    other = (1 + crowd.similar(r, data["sector"], data["allowed"][keep]).fillna(0)).cumprod().to_numpy()
    price, reading = close.ffill().to_numpy(), crowd.crowd_size(data["off"][keep]).to_numpy()
    size, out = data["size"][keep].to_numpy(), []
    for day, k in crowd.starts(fire[keep], data["allowed"][keep]):
        enter, end = day + 1, day + 1 + crowd.LONGEST + crowd.AGAINST_DAYS + 1
        if end >= len(days) or np.isnan(price[enter, k]):
            continue
        cut = slice(enter, end)
        out.append({"start": days[day], "ends": days[end], "share": shares[k], "size": size[day, k],
                    **crowd.ride(price[cut, k], other[cut, k], reading[cut, k], size[day, k])})
    return pd.DataFrame(out)


def main(name: str, path: str):
    if name != "early":
        raise SystemExit("Only the early years are open.")
    data = pd.read_pickle(path)
    s = crowd.signals(data["close"], data["vol"], data["off"], data["near"], data["sector"], data["allowed"])
    real = crowd.stretch(rides(data, s["big"] & s["quiet"] & s["crowd"], crowd.EARLY_END), name)
    pool = crowd.stretch(rides(data, s["big"], crowd.EARLY_END), name)
    ways = [crowd.NEVER, *crowd.WAYS, crowd.NOW, *(f"{crowd.AFTER}: {w}" for w in crowd.WAYS)]
    result = {"rides": len(real), "climbs": len(pool), "from": str(real["start"].min().date()), "to": str(real["start"].max().date()),
              "ways": {w: crowd.summary(real, pool, w) for w in ways},
              "days": {w: float(real[f"days: {w}"].mean()) for w in (crowd.NEVER, *crowd.WAYS)},
              "by_size": {z: {w: float(g[w].mean()) for w in ways} | {"rides": len(g)} for z, g in real.groupby("size")}}
    result["picked"] = max(crowd.WAYS, key=lambda w: result["ways"][w]["per_risk"])
    result["passed"] = crowd.passed(result["ways"][result["picked"]])
    store = feeds.DATA / "crowd_test.json"
    every = json.loads(store.read_text()) if store.exists() else {}
    every[name] = result
    store.write_text(json.dumps(every, indent=1) + "\n")
    print("rides", result["rides"], "climbs", result["climbs"], result["from"], result["to"], "picked", result["picked"], "passed", result["passed"])
    print(pd.DataFrame(result["ways"]).T.round(3).to_string())
    print({w: round(d, 1) for w, d in result["days"].items()})
    print(pd.DataFrame(result["by_size"]).round(2).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
