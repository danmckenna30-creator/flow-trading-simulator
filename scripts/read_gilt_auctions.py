"""Store the UK's gilt auctions in data/, from the DMO's own list.

    pip install xlrd
    python scripts/read_gilt_auctions.py "Outright Gilt Auctions.xls"

Download the list by hand: dmo.gov.uk, report D2.1A, Excel. The DMO also lists every gilt it has
issued, but by the day they were delivered, which is a day after the auction.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal import feeds  # noqa: E402


def read(raw: pd.DataFrame) -> pd.DataFrame:
    """Ordinary gilts only: the date, the name, how much was sold in the auction in £m, and years left by calendar year."""
    table = raw.iloc[:, :3].set_axis(["date", "gilt", "millions"], axis=1)
    table["date"] = pd.to_datetime(table["date"].astype(str).str[:10], format="%Y-%m-%d", errors="coerce")     # notes become blanks
    table = table.dropna()
    table = table[~table["gilt"].str.contains("index-linked", case=False)].copy()
    table["millions"] = table["millions"].astype(str).str.replace(",", "").astype(float)
    table["years"] = table["gilt"].str.extract(r"(20\d\d)\s*$")[0].astype(int) - table["date"].dt.year
    return table.sort_values(["date", "gilt"]).reset_index(drop=True)


if __name__ == "__main__":
    out = read(pd.read_excel(sys.argv[1], header=None))
    out.to_csv(feeds.DATA / "gilt_auctions.csv", index=False)
    print(f"{len(out)} auctions, {out['date'].min():%d %b %Y} to {out['date'].max():%d %b %Y}")
