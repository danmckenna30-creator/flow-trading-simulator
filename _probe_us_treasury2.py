"""
Probe alternative US Treasury yield sources.
Reference (15 Oct 2026): 2Y=4.77, 5Y=4.91, 10Y=5.10, 30Y=5.43
DO NOT COMMIT.
"""
import requests, json

REF = {"2Y": 4.77, "5Y": 4.91, "10Y": 5.10, "30Y": 5.43}

def validate(live, label):
    print(f"\n  --- {label} vs 15 Oct 2026 reference ---")
    for tenor, ref_val in REF.items():
        lv = live.get(tenor)
        if lv is not None:
            diff = lv - ref_val
            status = "OK" if abs(diff) < 0.15 else "LARGE GAP"
            print(f"  {tenor}: live={lv:.3f}%  ref={ref_val:.2f}%  diff={diff:+.3f}%  {status}")
        else:
            print(f"  {tenor}: N/A")

print("=== 1. Treasury Fiscal Data API ===")
try:
    # Fiscal Data: daily_treasury_yield_curve_rate
    url = (
        "https://api.fiscaldata.treasury.gov/services/api/v1/accounting/od/"
        "avg_interest_rates?fields=record_date,security_desc,avg_interest_rate_amt"
        "&filter=security_type_desc:eq:Market Based&sort=-record_date&page[size]=10"
    )
    r = requests.get(url, timeout=10)
    print(f"  Status: {r.status_code}")
    print(f"  Body[:400]: {r.text[:400]!r}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n=== 2. Treasury Fiscal Data — yield curve rates table ===")
try:
    # Try the correct endpoint name for yield curve
    url2 = (
        "https://api.fiscaldata.treasury.gov/services/api/v1/accounting/od/"
        "yield_curve?sort=-record_date&page[size]=5"
    )
    r2 = requests.get(url2, timeout=10)
    print(f"  Status: {r2.status_code}")
    print(f"  Body[:400]: {r2.text[:400]!r}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n=== 3. Fiscal Data API — search for yield curve dataset ===")
try:
    url3 = "https://api.fiscaldata.treasury.gov/services/api/v1/accounting/od/daily_treasury_yield_curve_rate?sort=-record_date&page[size]=2"
    r3 = requests.get(url3, timeout=10)
    print(f"  Status: {r3.status_code}")
    print(f"  Body[:600]: {r3.text[:600]!r}")
    if r3.status_code == 200:
        data = r3.json()
        rows = data.get("data", [])
        print(f"  Rows returned: {len(rows)}")
        if rows:
            last = rows[0]
            print(f"  Last row keys: {list(last.keys())}")
            print(f"  Last row: {last}")
            live = {
                "2Y":  float(last.get("bc_2year") or last.get("2_yr") or 0) or None,
                "5Y":  float(last.get("bc_5year") or last.get("5_yr") or 0) or None,
                "10Y": float(last.get("bc_10year") or last.get("10_yr") or 0) or None,
                "30Y": float(last.get("bc_30year") or last.get("30_yr") or 0) or None,
            }
            validate(live, "Fiscal Data yield curve")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n=== 4. FRED (Federal Reserve) ===")
# FRED provides all tenors via series IDs: DGS2, DGS5, DGS10, DGS30
# No API key required for single-series JSON observation endpoint
try:
    # FRED JSON API without key: rate limited but works for low traffic
    results = {}
    for tenor, series in [("2Y", "DGS2"), ("5Y", "DGS5"), ("10Y", "DGS10"), ("30Y", "DGS30")]:
        url4 = (
            f"https://api.stlouisfed.org/fred/series/observations"
            f"?series_id={series}&api_key=&file_type=json&sort_order=desc&limit=5"
        )
        r4 = requests.get(url4, timeout=10)
        print(f"  {series} status: {r4.status_code}  body[:150]: {r4.text[:150]!r}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n=== 5. Yahoo Finance ^FVX,^TNX,^TYX,^IRX — all tickers ===")
try:
    import yfinance as yf
    for ticker in ["^IRX", "^FVX", "^TNX", "^TYX"]:
        t = yf.Ticker(ticker)
        hist = t.history(period="5d")
        if not hist.empty:
            val = hist["Close"].iloc[-1]
            print(f"  {ticker}: {val:.3f}%")
        else:
            print(f"  {ticker}: empty")
except Exception as e:
    print(f"  ERROR: {e}")
