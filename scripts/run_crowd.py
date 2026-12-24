"""Test riding the crowd on one stretch of years, and store the answer for the app.

    python scripts/run_crowd.py early tables.pkl       the five ways of getting off
    python scripts/run_crowd.py search tables.pkl      getting in earlier, on the early years only
    python scripts/run_crowd.py rides tables.pkl       save every ride in those years for the lab page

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


def signal(data: dict, **how) -> dict:
    return crowd.signals(*(data[k] for k in ("close", "vol", "off", "filed", "sector", "allowed")), **how)


def rides(data: dict, fire: pd.DataFrame, until: pd.Timestamp, gap: int = crowd.LONGEST + crowd.MONTH, window: int = crowd.MONTH) -> pd.DataFrame:
    """Every ride that starts and finishes by a date, with the profit from each way of getting off."""
    keep = data["close"].index <= until
    close = data["close"][keep]
    days, shares = close.index, close.columns
    r = close.pct_change(fill_method=None)
    other = (1 + crowd.similar(r, data["sector"], data["allowed"][keep]).fillna(0)).cumprod().to_numpy()
    price, reading = close.ffill().to_numpy(), crowd.crowd_size(data["off"][keep]).to_numpy()
    size, out = data["size"][keep].to_numpy(), []
    for day, k in crowd.starts(fire[keep], data["allowed"][keep], gap):
        enter, end = day + 1, day + 1 + crowd.LONGEST + crowd.AGAINST_DAYS + 1
        if end >= len(days) or np.isnan(price[enter, k]):
            continue
        cut, began = slice(enter, end), max(day - window, 0)
        out.append({"start": days[day], "ends": days[end], "share": shares[k], "size": size[day, k],
                    "missed": (price[enter, k] / price[began, k] - other[enter, k] / other[began, k]) * 100,
                    **crowd.ride(price[cut, k], other[cut, k], reading[cut, k], size[day, k])})
    return pd.DataFrame(out)


def save(name: str, result: dict):
    store = feeds.DATA / "crowd_test.json"
    every = json.loads(store.read_text()) if store.exists() else {}
    every[name] = result
    store.write_text(json.dumps(every, indent=1) + "\n")


def early(data: dict):
    s = signal(data)
    real = crowd.stretch(rides(data, s["big"] & s["quiet"] & s["crowd"], crowd.EARLY_END), "early")
    pool = crowd.stretch(rides(data, s["big"], crowd.EARLY_END), "early")
    ways = [crowd.NEVER, *crowd.WAYS, crowd.NOW, *(f"{crowd.AFTER}: {w}" for w in crowd.WAYS)]
    result = {"rides": len(real), "climbs": len(pool), "from": str(real["start"].min().date()), "to": str(real["start"].max().date()),
              "ways": {w: crowd.summary(real, pool, w) for w in ways},
              "days": {w: float(real[f"days: {w}"].mean()) for w in (crowd.NEVER, *crowd.WAYS)},
              "by_size": {z: {w: float(g[w].mean()) for w in ways} | {"rides": len(g)} for z, g in real.groupby("size")}}
    result["picked"] = max(crowd.WAYS, key=lambda w: result["ways"][w]["per_risk"])
    result["passed"] = crowd.passed(result["ways"][result["picked"]])
    save("early", result)
    print("rides", result["rides"], "climbs", result["climbs"], "picked", result["picked"], "passed", result["passed"])
    print(pd.DataFrame(result["ways"]).T.round(3).to_string())


def every_version(data: dict):
    """The rides for each of the 30 signals, early years only."""
    for window in crowd.WINDOWS:
        for climb in crowd.CLIMBS:
            for size in crowd.CROWDS:
                s = signal(data, window=window, climb=climb, crowd=size)
                fire = s["big"] & s["quiet"] & s["crowd"]
                yield (window, climb, size), crowd.stretch(rides(data, fire, crowd.EARLY_END, window=window), "early")


def on_random_days(data: dict) -> pd.DataFrame:
    shape = data["close"].shape
    anywhere = pd.DataFrame(np.random.default_rng(7).random(shape) < 0.02, data["close"].index, data["close"].columns)
    return crowd.stretch(rides(data, anywhere, crowd.EARLY_END, gap=1), "early")


def save_rides(data: dict):
    """Only dates, sectors and results are kept. No prices and no company names."""
    ways, parts = [crowd.NEVER, *crowd.WAYS, crowd.NOW, *crowd.MORE], []
    for (window, climb, size), t in [*every_version(data), ((0, 0, 0), on_random_days(data))]:
        parts.append(t[["start", "size", *ways]].assign(sector=t["share"].map(data["sector"]), window=window, climb=climb, crowd=size))
    table = pd.concat(parts, ignore_index=True)
    table[ways] = table[ways].round(2).astype("float32")
    table[["size", "sector"]] = table[["size", "sector"]].astype("category")
    table.astype({"window": "int8", "climb": "float32", "crowd": "float32"}).to_parquet(feeds.DATA / "crowd_rides.parquet", compression="zstd")
    print(len(table), "rides")


def search(data: dict):
    found, waits = {}, {}
    for (window, climb, size), t in every_version(data):
        found[window, climb, size] = t
        if climb == 0 and size == crowd.CROWD:           # the same crowd, spotted sooner or later
            waits[window] = {"rides": len(t), "missed": float(t["missed"].mean()),
                             **{w: {"average": float(t[w].mean()), "won": float((t[w] > 0).mean()), "good": float(t[w].quantile(0.95)),
                                    "worst": float(t[w].quantile(0.05))} for w in (*crowd.WAYS, crowd.NEVER)}}
    pool = on_random_days(data)
    result = crowd.search(found, pool)
    table = result.pop("table")
    save("search", result | {"random": len(pool), "waits": waits, "made_money": float((table["average"] > 0).mean())})
    print({k: v for k, v in result.items()}, "random rides", len(pool), "versions that made money", (table["average"] > 0).sum())
    print(table.head(8).round(3).to_string())
    print(pd.DataFrame({w: {"rides": v["rides"], "missed": v["missed"], **{k: v[k]["average"] for k in (*crowd.WAYS, crowd.NEVER)},
                            "won, two weeks": v[crowd.TIME]["won"], "good, never": v[crowd.NEVER]["good"],
                            "worst, never": v[crowd.NEVER]["worst"]} for w, v in waits.items()}).round(2).to_string())


if __name__ == "__main__":
    {"early": early, "search": search, "rides": save_rides}[sys.argv[1]](pd.read_pickle(sys.argv[2]))
