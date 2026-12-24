"""Which data each stage is allowed to see. The last stretch stays locked until the end."""
from __future__ import annotations

import pandas as pd

BUILD_END, TUNE_END = pd.Timestamp("2018-02-28"), pd.Timestamp("2022-06-30")
FINAL_END = pd.Timestamp("2026-11-30")      # anything newer has not been seen by any algo


class Locked(Exception):
    pass


def period(frame, name: str, unlock: bool = False):
    """The build, tune or final stretch of a dated table.

    The final stretch only opens with unlock=True. Do that once, when nothing is left to
    change. After that it is no longer data the algo has never seen.
    """
    if name == "build":
        return frame[frame.index <= BUILD_END]
    if name == "tune":
        return frame[(frame.index > BUILD_END) & (frame.index <= TUNE_END)]
    if name == "final":
        if not unlock:
            raise Locked("The final test data stays locked until the algo is finished.")
        return frame[(frame.index > TUNE_END) & (frame.index <= FINAL_END)]
    raise ValueError(f"No period called {name}.")


def known_by(frame, name: str, unlock: bool = False):
    """Everything up to the end of a period. An algo sitting an exam can still remember earlier years."""
    exam = period(frame, name, unlock)
    return frame[frame.index <= exam.index[-1]]
