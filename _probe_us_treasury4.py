"""
Probe 4 — verify CME Micro Treasury Yield futures as a complete 4-tenor solution.
Tickers: 2YY=F, 5YY=F, 10YY=F, 30YY=F
Reference (15 Oct 2026): 2Y=4.77, 5Y=4.91, 10Y=5.10, 30Y=5.43
DO NOT COMMIT.
"""
import yfinance as yf

REF = {"2Y": 4.77, "5Y": 4.91, "10Y": 5.10, "30Y": 5.43}

TICKERS = [
    ("2Y",  "2YY=F"),
    ("5Y",  "5YY=F"),
    ("10Y", "10YY=F"),
    ("30Y", "30YY=F"),
]

print("=== CME Micro Treasury Yield Futures ===")
print("(These contracts price in yield%, so Close = yield%)")
print()
for tenor, ticker in TICKERS:
    t = yf.Ticker(ticker)
    hist = t.history(period="5d")
    if not hist.empty:
        val = hist["Close"].iloc[-1]
        date = hist.index[-1].date()
        ref_val = REF[tenor]
        diff = val - ref_val
        status = "OK" if abs(diff) < 0.15 else "LARGE GAP"
        print(f"  {ticker:8s} {tenor}: {val:.3f}%  date={date}  ref={ref_val:.2f}%  diff={diff:+.3f}%  {status}")
    else:
        print(f"  {ticker:8s} {tenor}: empty history")

print()
print("=== Current CBOE tickers (for comparison) ===")
CBOE = [
    ("3M",  "^IRX",  "discount basis, NOT 2Y proxy"),
    ("5Y",  "^FVX",  ""),
    ("10Y", "^TNX",  ""),
    ("30Y", "^TYX",  ""),
]
for tenor, ticker, note in CBOE:
    t = yf.Ticker(ticker)
    hist = t.history(period="5d")
    if not hist.empty:
        val = hist["Close"].iloc[-1]
        print(f"  {ticker:6s} {tenor}: {val:.3f}%  {note}")
    else:
        print(f"  {ticker:6s} {tenor}: empty history")

print()
print("=== Also check Fiscal Data API metadata ===")
import requests
# Find all available datasets
try:
    r = requests.get(
        "https://api.fiscaldata.treasury.gov/services/api/v1/?page[size]=50&filter=name:eq:Daily Treasury Par Yield Curve Rates",
        timeout=8
    )
    print(f"  Metadata status: {r.status_code}")
    print(f"  Body[:500]: {r.text[:500]!r}")
except Exception as e:
    print(f"  Metadata ERROR: {e}")

# Try the direct dataset search
try:
    r2 = requests.get(
        "https://api.fiscaldata.treasury.gov/services/api/v1/",
        timeout=8
    )
    print(f"\n  Root status: {r2.status_code}")
    print(f"  Root body[:300]: {r2.text[:300]!r}")
except Exception as e:
    print(f"  Root ERROR: {e}")
