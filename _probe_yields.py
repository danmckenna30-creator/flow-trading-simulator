"""
Probe script — tests all candidate UK gilt yield sources + confirms US curve.
DO NOT COMMIT. Run with: python _probe_yields.py
"""
import yfinance as yf
import requests
import io
import pandas as pd
from datetime import datetime, timedelta

TIMEOUT = 10

print("=" * 60)
print("1. US CURVE — current live values from ^IRX/^FVX/^TNX/^TYX")
print("=" * 60)
for sym, label in [("^IRX","3M"), ("^FVX","5Y"), ("^TNX","10Y"), ("^TYX","30Y")]:
    try:
        hist = yf.Ticker(sym).history(period="5d")
        if hist is not None and len(hist) > 0:
            val = float(hist["Close"].iloc[-1])
            print(f"  {sym} ({label}): {val:.3f}%  (rows={len(hist)}, last={hist.index[-1].date()})")
        else:
            print(f"  {sym} ({label}): EMPTY HISTORY")
    except Exception as e:
        print(f"  {sym} ({label}): ERROR — {e}")

print()
print("=" * 60)
print("2. UK GILTS — Yahoo Finance gilt ETF .info['yield']")
print("=" * 60)
for sym in ["IGLS.L","IGLT.L","VGOV.L","GLTL.L"]:
    try:
        info = yf.Ticker(sym).info
        y = info.get("yield")
        print(f"  {sym}: yield={y}  (raw) => {round(y*100,3) if y else 'None'}%")
    except Exception as e:
        print(f"  {sym}: ERROR — {e}")

print()
print("=" * 60)
print("3. UK GILTS — Yahoo Finance bond yield tickers")
print("=" * 60)
for sym, label in [
    ("^TMBMKGB-02Y","UK 2Y"), ("^TMBMKGB-05Y","UK 5Y"),
    ("^TMBMKGB-10Y","UK 10Y"), ("^TMBMKGB-30Y","UK 30Y"),
    ("GBGB2=RR","UK 2Y Reuters"), ("GBGB10=RR","UK 10Y Reuters"),
]:
    try:
        hist = yf.Ticker(sym).history(period="5d")
        if hist is not None and len(hist) > 0:
            val = float(hist["Close"].iloc[-1])
            print(f"  {sym} ({label}): {val:.4f}  rows={len(hist)}")
        else:
            print(f"  {sym} ({label}): EMPTY")
    except Exception as e:
        print(f"  {sym} ({label}): ERROR — {e}")

print()
print("=" * 60)
print("4. Bank of England IADB — nominal gilt par yields")
print("   Series IUMAAJNB (2Y), IUMAAJND (5Y), IUMAAJNJ (10Y), IUMAAJNT (30Y)")
print("=" * 60)
# BoE IADB programmatic CSV export
# Series codes from BoE website: IUMAAJNB=2yr, IUMAAJND=5yr, IUMAAJNJ=10yr, IUMAAJNT=30yr
# (nominal zero-coupon spot rates from the Svensson model)
today = datetime.now()
start = today - timedelta(days=10)
boe_url = (
    "https://www.bankofengland.co.uk/boeapps/iadb/fromshowcolumns.asp"
    "?Travel=NIxSUx&FromSeries=1&ToSeries=50"
    f"&DAT=RNG&FD={start.day}&FM={start.strftime('%b')}&FY={start.year}"
    f"&TD={today.day}&TM={today.strftime('%b')}&TY={today.year}"
    "&VFD=Y&html.x=66&html.y=26"
    "&C=IUMAAJNB&C=IUMAAJND&C=IUMAAJNJ&C=IUMAAJNT"
    "&Filter=N"
)
print(f"  URL: {boe_url}")
try:
    r = requests.get(boe_url, timeout=TIMEOUT,
                     headers={"User-Agent": "Mozilla/5.0"})
    print(f"  Status: {r.status_code}  Content-Type: {r.headers.get('Content-Type','?')[:60]}")
    print(f"  Body preview: {r.text[:300]!r}")
except Exception as e:
    print(f"  ERROR: {e}")

print()
print("=" * 60)
print("5. Bank of England IADB — CSV export endpoint variant")
print("=" * 60)
# Alternative BoE CSV export URL pattern sometimes seen
boe_csv_url = (
    "https://www.bankofengland.co.uk/boeapps/iadb/fromshowcolumns.asp"
    "?Travel=NIxSUx&FromSeries=1&ToSeries=50"
    f"&DAT=RNG&FD={start.day}&FM={start.strftime('%b')}&FY={start.year}"
    f"&TD={today.day}&TM={today.strftime('%b')}&TY={today.year}"
    "&VFD=Y&CSVF=TT&html.x=66&html.y=26"
    "&C=IUMAAJNB&C=IUMAAJND&C=IUMAAJNJ&C=IUMAAJNT"
    "&Filter=N"
)
print(f"  URL: {boe_csv_url}")
try:
    r = requests.get(boe_csv_url, timeout=TIMEOUT,
                     headers={"User-Agent": "Mozilla/5.0"})
    print(f"  Status: {r.status_code}  Content-Type: {r.headers.get('Content-Type','?')[:60]}")
    print(f"  Body preview: {r.text[:400]!r}")
except Exception as e:
    print(f"  ERROR: {e}")

print()
print("=" * 60)
print("6. UK DMO — benchmark gilt yields CSV")
print("=" * 60)
dmo_url = "https://www.dmo.gov.uk/data/ExportData?dataSource=Yields+on+benchmark+gilts"
print(f"  URL: {dmo_url}")
try:
    r = requests.get(dmo_url, timeout=TIMEOUT,
                     headers={"User-Agent": "Mozilla/5.0"})
    print(f"  Status: {r.status_code}  Content-Type: {r.headers.get('Content-Type','?')[:60]}")
    print(f"  Body preview: {r.text[:400]!r}")
except Exception as e:
    print(f"  ERROR: {e}")

print()
print("=" * 60)
print("7. UK DMO — gilt prices and yields API alternative")
print("=" * 60)
dmo2_url = "https://www.dmo.gov.uk/data/pdfdatareport?reportCode=D3D"
print(f"  URL: {dmo2_url}")
try:
    r = requests.get(dmo2_url, timeout=TIMEOUT,
                     headers={"User-Agent": "Mozilla/5.0"})
    print(f"  Status: {r.status_code}  Content-Type: {r.headers.get('Content-Type','?')[:60]}")
    print(f"  Body preview: {r.text[:300]!r}")
except Exception as e:
    print(f"  ERROR: {e}")

print()
print("=" * 60)
print("8. BoE yield curve data page — static Excel download links")
print("=" * 60)
# The BoE publishes Excel files of the full yield curve, linked from this page.
# Try to get the direct Excel URL.
boe_stats_url = "https://www.bankofengland.co.uk/statistics/yield-curves"
print(f"  Fetching: {boe_stats_url}")
try:
    r = requests.get(boe_stats_url, timeout=TIMEOUT,
                     headers={"User-Agent": "Mozilla/5.0"})
    print(f"  Status: {r.status_code}")
    # Look for .xlsx links in the HTML
    import re
    xlsx_links = re.findall(r'href="([^"]*\.xlsx[^"]*)"', r.text)
    csv_links  = re.findall(r'href="([^"]*\.csv[^"]*)"',  r.text)
    xls_links  = re.findall(r'href="([^"]*\.xls[^"]*)"',  r.text)
    print(f"  .xlsx links found: {xlsx_links[:5]}")
    print(f"  .xls  links found: {xls_links[:5]}")
    print(f"  .csv  links found: {csv_links[:5]}")
except Exception as e:
    print(f"  ERROR: {e}")

print()
print("Done.")
