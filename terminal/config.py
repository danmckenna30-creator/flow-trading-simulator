"""Instruments and settings. Change what the terminal covers here."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Instrument:
    name: str
    ticker: str       # Yahoo Finance
    group: str
    fred: str = ""    # backup series if Yahoo is down
    decimals: int = 2

    @property
    def slug(self) -> str:
        """The name in a web address: "S&P 500" is s-and-p-500."""
        return "-".join("".join(c if c.isalnum() else " " for c in self.name.lower().replace("&", " and ")).split())


INSTRUMENTS = [
    Instrument("S&P 500", "^GSPC", "Equities", "SP500", 0),
    Instrument("NASDAQ 100", "^NDX", "Equities", "NASDAQ100", 0),
    Instrument("FTSE 100", "^FTSE", "Equities", "", 0),
    Instrument("VIX", "^VIX", "Equities", "VIXCLS", 1),
    Instrument("GBP/USD", "GBPUSD=X", "FX", "DEXUSUK", 4),
    Instrument("EUR/USD", "EURUSD=X", "FX", "DEXUSEU", 4),
    Instrument("USD/JPY", "JPY=X", "FX", "DEXJPUS", 2),
    Instrument("Brent crude", "BZ=F", "Energy", "", 2),
    Instrument("WTI crude", "CL=F", "Energy", "", 2),
    Instrument("Natural gas", "NG=F", "Energy", "", 2),
    Instrument("Gold", "GC=F", "Metals", "", 0),
    Instrument("Silver", "SI=F", "Metals", "", 2),
    Instrument("Copper", "HG=F", "Metals", "", 3),
    Instrument("Corn", "ZC=F", "Agriculture", "", 0),
    Instrument("Wheat", "ZW=F", "Agriculture", "", 0),
]
BY_NAME = {i.name: i for i in INSTRUMENTS}
COMMODITIES = [i.name for i in INSTRUMENTS if i.group in ("Energy", "Metals", "Agriculture")]

SECTORS = {
    "XLK": "Technology", "XLF": "Financials", "XLV": "Health care", "XLY": "Consumer discretionary",
    "XLP": "Consumer staples", "XLE": "Energy", "XLI": "Industrials", "XLB": "Materials",
    "XLRE": "Real estate", "XLU": "Utilities", "XLC": "Communication services",
}
CYCLICAL = {"Technology", "Consumer discretionary", "Financials", "Industrials", "Materials"}
DEFENSIVE = {"Consumer staples", "Utilities", "Health care"}

# Trade ideas can use anything here.
IDEA_ASSETS = {
    **{i.name: i.ticker for i in INSTRUMENTS},
    "US 10Y Treasuries (IEF)": "IEF", "US 30Y Treasuries (TLT)": "TLT", "UK gilts (IGLT)": "IGLT.L",
    "NVIDIA": "NVDA", "Apple": "AAPL", "Microsoft": "MSFT", "Amazon": "AMZN",
}
# These have their own pages too, opened from Equities and Trade ideas. They aren't in the front page tables.
MORE_MARKETS = [
    Instrument("SPY", "SPY", "US sectors"),
    *(Instrument(f"{name} sector", ticker, "US sectors") for ticker, name in SECTORS.items()),
    *(Instrument(name, ticker, "Bond funds" if "(" in name else "Shares") for name, ticker in IDEA_ASSETS.items() if name not in BY_NAME),
]
MARKET_PAGES = BY_NAME | {i.name: i for i in MORE_MARKETS}
MARKET_SLUGS = {i.slug: i for i in MARKET_PAGES.values()}

# Names used by ideas saved in version 1 of the app.
OLD_IDEA_NAMES = {
    "NASDAQ": "^IXIC", "Brent Crude": "BZ=F", "Natural Gas": "NG=F", "US 10Y (IEF)": "IEF",
    "US 30Y (TLT)": "TLT", "NVIDIA (NVDA)": "NVDA", "Apple (AAPL)": "AAPL",
}

TENORS = ["2Y", "5Y", "10Y", "30Y"]
