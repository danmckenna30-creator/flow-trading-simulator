"""
Probe 3 — find a live 2Y US Treasury yield.
Reference (15 Oct 2026): 2Y=4.77, 5Y=4.91, 10Y=5.10, 30Y=5.43
DO NOT COMMIT.
"""
import requests, yfinance as yf

REF_2Y = 4.77

def check_yf(ticker, label=""):
    t = yf.Ticker(ticker)
    try:
        hist = t.history(period="5d")
        if not hist.empty:
            val = hist["Close"].iloc[-1]
            diff = val - REF_2Y
            status = "OK" if abs(diff) < 0.15 else "LARGE GAP"
            print(f"  {ticker:20s} ({label}): {val:.3f}%  diff={diff:+.3f}% {status}")
        else:
            print(f"  {ticker:20s} ({label}): empty history")
    except Exception as e:
        print(f"  {ticker:20s} ({label}): ERROR {e}")

print("=== Yahoo Finance 2Y Treasury candidates ===")
# CBOE/Treasury yield indices
for ticker, label in [
    ("^IRX",        "CBOE 3M T-bill (discount basis)"),
    ("^FVX",        "CBOE 5Y Treasury"),
    ("^TNX",        "CBOE 10Y Treasury"),
    ("2YY=F",       "2Y Treasury futures?"),
    ("ZT=F",        "2Y Treasury note futures"),
    ("^TMBMKUS-02Y","TMB 2Y marker?"),
    ("^UST2Y",      "US 2Y?"),
    ("^US2Y",       "US 2Y?"),
    ("^2YT",        "2YT?"),
]:
    check_yf(ticker, label)

print("\n=== Fiscal Data API — find the right yield curve endpoint ===")
# Try dataset listing to find the yield curve rates table
for path in [
    "daily_treasury_yield_curve_rate",
    "treasury_constant_maturity_rate",
    "daily_treasury_par_yield_curve_rates",
]:
    url = f"https://api.fiscaldata.treasury.gov/services/api/v1/accounting/od/{path}?page[size]=1&sort=-record_date"
    try:
        r = requests.get(url, timeout=8)
        print(f"  {path}: status={r.status_code} body[:120]={r.text[:120]!r}")
    except Exception as e:
        print(f"  {path}: ERROR {e}")

print("\n=== Treasury XML — alternative base URLs ===")
# Try different base URLs for the Treasury XML feed
for url_template in [
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=202610",
    "https://treasurydirect.gov/GA-FI/FedInvest/selectSecurityType.htm",
    "https://www.treasurydirect.gov/TA_WS/securities/announced?format=json&type=Note&pagesize=5",
]:
    try:
        r = requests.get(url_template, timeout=5)
        print(f"  status={r.status_code} url={url_template[:80]}  body[:100]={r.text[:100]!r}")
    except Exception as e:
        print(f"  url={url_template[:80]} ERROR: {e}")

print("\n=== Alpha Vantage — free tier, no key test ===")
# Alpha Vantage treasury rates endpoint (no key returns limited data)
try:
    url = "https://www.alphavantage.co/query?function=TREASURY_YIELD&interval=daily&maturity=2year&apikey=demo"
    r = requests.get(url, timeout=8)
    print(f"  status={r.status_code} body[:300]={r.text[:300]!r}")
except Exception as e:
    print(f"  ERROR: {e}")
