"""Keep the closing prices, highs and lows of every futures contract a trade can be in, before Yahoo deletes them.

Runs each weekday night from .github/workflows/contracts.yml, and saves data/contracts.csv. Recent days are replaced, because the newest
closes can get small corrections. Everything older stays exactly as it was.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import contracts  # noqa: E402
from terminal import feeds  # noqa: E402

FIRST = pd.Timestamp("2026-12-01")
RECENT = pd.Timedelta(days=7)
ENOUGH = 0.8


def merged(old: dict[str, pd.Series], new: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    """A day already kept only changes if it's in the last week."""
    out = []
    for c in sorted({*old, *new.columns}):
        none = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
        kept, got = old.get(c, none), new[c].dropna() if c in new else none
        got = got[(got.index >= FIRST) & (got.index < today) & (got > 0)]                 # today isn't a close yet
        got = got[~got.index.isin(kept.index) | (got.index >= today - RECENT)]
        both = pd.concat([kept, got])
        both = both[~both.index.duplicated(keep="last")].sort_index()
        out.append(pd.DataFrame({"date": both.index, "contract": c, "close": both.round(6).to_numpy()}))
    return pd.concat(out).sort_values(["contract", "date"])


def table(old: pd.DataFrame, new: dict[str, pd.DataFrame], today: pd.Timestamp) -> pd.DataFrame:
    """Every day with a close, and its high and low if they arrived. Yahoo can send those a day late."""
    out = None
    for field in ("close", "high", "low"):
        kept = {c: x.set_index("date")[field].dropna() for c, x in old.groupby("contract")} if field in old else {}
        part = merged(kept, new[field], today).rename(columns={"close": field})
        out = part if out is None else out.merge(part, how="left", on=["date", "contract"])
    return out


def main() -> int:
    now = pd.Timestamp.now(tz="UTC")
    names = [c for t in contracts.LISTED for c in contracts.needed(t, now, ahead=30)]       # the next month too, since a roll needs both
    new = feeds.yahoo(names, "3mo")
    if len(new.columns) < ENOUGH * len(names):
        print(f"Only {len(new.columns)} of {len(names)} contracts arrived, so nothing was saved.")
        return 1
    today = now.tz_localize(None).normalize() + (pd.Timedelta(days=1) if now.hour >= 23 else pd.Timedelta(0))
    path = feeds.DATA / "contracts.csv"
    old = pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame({"date": [], "contract": [], "close": []})
    kept = table(old, {"close": new, "high": feeds.yahoo(names, "3mo", "High"), "low": feeds.yahoo(names, "3mo", "Low")}, today)
    kept.to_csv(path, index=False, date_format="%Y-%m-%d")
    print(f"{len(new.columns)} of {len(names)} contracts, {len(kept)} days kept, {int(kept[['high', 'low']].isna().any(axis=1).sum())} without a high and low. Missing: {', '.join(sorted(set(names) - set(new.columns))) or 'none'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
