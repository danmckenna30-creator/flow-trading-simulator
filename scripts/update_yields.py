"""Refresh the yield history stored in data/. Run every month or two:

    python scripts/update_yields.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal import feeds  # noqa: E402

for name, frame in {"gilt_curve.csv": feeds.gilt_archive(), "swap_curve.csv": feeds.swap_archive(),
                    "ust_curve.csv": feeds.us_curve(),
                    "sonia.csv": feeds.fred(["IUDSOIA"], "2004-12-01").dropna().set_axis(["sonia"], axis=1)}.items():
    frame.to_csv(feeds.DATA / name, index_label="date")
    print(f"{name}: {len(frame)} days, {frame.index[0].date()} to {frame.index[-1].date()}")
