"""Keep the closing prices of every futures contract a trade can be in, before Yahoo deletes them.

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


def main() -> int:
    now = pd.Timestamp.now(tz="UTC")
    names = [c for t in contracts.LISTED for c in contracts.needed(t, now, ahead=30)]       # the next month too, since a roll needs both
    new = feeds.yahoo(names, "3mo")
    if len(new.columns) < ENOUGH * len(names):
        print(f"Only {len(new.columns)} of {len(names)} contracts arrived, so nothing was saved.")
        return 1
    today = now.tz_localize(None).normalize() + (pd.Timedelta(days=1) if now.hour >= 23 else pd.Timedelta(0))
    table = merged(feeds.contract_history(), new, today)
    table.to_csv(feeds.DATA / "contracts.csv", index=False, date_format="%Y-%m-%d")
    print(f"{len(new.columns)} of {len(names)} contracts, {len(table)} closing prices kept. Missing: {', '.join(sorted(set(names) - set(new.columns))) or 'none'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
