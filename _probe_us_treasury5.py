"""
Probe 5 — pandas_datareader FRED (no API key path) and 2YY=F staleness check.
Reference (15 Oct 2026): 2Y=4.77, 5Y=4.91, 10Y=5.10, 30Y=5.43
DO NOT COMMIT.
"""
import datetime, yfinance as yf

REF = {"2Y": 4.77, "5Y": 4.91, "10Y": 5.10, "30Y": 5.43}

# ── 1. How stale is 2YY=F exactly? ─────────────────────────────────────────
print("=== 1. 2YY=F staleness check ===")
t = yf.Ticker("2YY=F")
hist = t.history(period="10d")
print(f"  Rows returned: {len(hist)}")
if not hist.empty:
    print("  All rows (date → close):")
    for dt, row in hist.iterrows():
        print(f"    {dt.date()}  {row['Close']:.3f}%  volume={int(row['Volume'])}")

# ── 2. CBOE tickers — how recent is their data? ────────────────────────────
print("\n=== 2. CBOE ticker freshness ===")
for ticker in ["^IRX", "^FVX", "^TNX", "^TYX"]:
    h = yf.Ticker(ticker).history(period="5d")
    if not h.empty:
        last_date = h.index[-1].date()
        last_val  = h["Close"].iloc[-1]
        print(f"  {ticker}: {last_val:.3f}%  last date={last_date}")
    else:
        print(f"  {ticker}: empty")

# ── 3. pandas_datareader FRED ──────────────────────────────────────────────
print("\n=== 3. pandas_datareader FRED (no API key) ===")
try:
    import pandas_datareader.data as web
    end = datetime.date.today()
    start = end - datetime.timedelta(days=7)
    for series, tenor in [("DGS2","2Y"),("DGS5","5Y"),("DGS10","10Y"),("DGS30","30Y")]:
        try:
            df = web.DataReader(series, "fred", start, end)
            df = df.dropna()
            if not df.empty:
                val = float(df.iloc[-1])
                last_date = df.index[-1].date()
                ref_val = REF[tenor]
                diff = val - ref_val
                print(f"  {series} ({tenor}): {val:.3f}%  date={last_date}  diff={diff:+.3f}%  {'OK' if abs(diff)<0.15 else 'LARGE GAP'}")
            else:
                print(f"  {series}: empty")
        except Exception as e:
            print(f"  {series}: ERROR {e}")
except ImportError:
    print("  pandas_datareader not installed")
except Exception as e:
    print(f"  Overall ERROR: {e}")

# ── 4. Try Fiscal Data with correct URL structure ────────────────────────────
print("\n=== 4. Fiscal Data API — correct base URL ===")
import requests
# The dataset endpoint structure is: /services/api/v1/{endpoint}/{table}
# Known working example from Treasury docs
for url in [
    "https://api.fiscaldata.treasury.gov/services/api/v1/accounting/od/avg_interest_rates?page[size]=1&sort=-record_date&filter=security_desc:eq:2-Year Treasury Note",
    "https://api.fiscaldata.treasury.gov/services/api/v1/debt/daily_statement/daily_debt_subject_to_limit?sort=-record_date&page[size]=1",
    "https://api.fiscaldata.treasury.gov/services/api/v1/",
]:
    try:
        r = requests.get(url, timeout=8)
        print(f"  {url[-70:]}: status={r.status_code}  body[:80]={r.text[:80]!r}")
    except Exception as e:
        print(f"  {url[-70:]}: ERROR {e}")
