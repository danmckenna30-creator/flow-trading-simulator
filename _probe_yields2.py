"""
Probe 2 — dig into BoE IADB response and try more data sources.
DO NOT COMMIT.
"""
import requests
import io
import re
import pandas as pd
from datetime import datetime, timedelta

TIMEOUT = 15
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

today = datetime.now()
start = today - timedelta(days=14)

def fmt_date(d):
    return d.day, d.strftime('%b'), d.year

fd, fm, fy = fmt_date(start)
td, tm, ty = fmt_date(today)

# ── 1. Inspect BoE IADB HTML for data tables ──────────────────────────────
print("=" * 60)
print("1. BoE IADB HTML — looking for data tables in the response")
print("=" * 60)
boe_url = (
    f"https://www.bankofengland.co.uk/boeapps/iadb/fromshowcolumns.asp"
    f"?Travel=NIxSUx&FromSeries=1&ToSeries=50"
    f"&DAT=RNG&FD={fd}&FM={fm}&FY={fy}"
    f"&TD={td}&TM={tm}&TY={ty}"
    f"&VFD=Y&html.x=66&html.y=26"
    f"&C=IUMAAJNB&C=IUMAAJND&C=IUMAAJNJ&C=IUMAAJNT"
    f"&Filter=N"
)
try:
    r = requests.get(boe_url, timeout=TIMEOUT, headers=HEADERS)
    # Try to parse HTML tables
    try:
        tables = pd.read_html(io.StringIO(r.text))
        print(f"  Found {len(tables)} HTML table(s)")
        for i, t in enumerate(tables):
            print(f"  Table {i}: shape={t.shape}")
            print(f"  Columns: {list(t.columns)}")
            print(f"  First few rows:\n{t.head(3)}")
            print()
    except Exception as e:
        print(f"  No HTML tables parseable: {e}")

    # Look for numeric values in the body text
    nums = re.findall(r'\b[45]\.\d{2,4}\b', r.text)
    print(f"  Numbers ~4-5% in body: {nums[:20]}")

    # Find all hrefs for download links
    links = re.findall(r'href=["\']([^"\']*(?:csv|export|download|xls)[^"\']*)["\']', r.text, re.IGNORECASE)
    print(f"  Download links found: {links[:10]}")
except Exception as e:
    print(f"  ERROR: {e}")

# ── 2. Try the BoE IADB with the correct CSV download format ──────────────
print()
print("=" * 60)
print("2. BoE IADB — CSV download with CSVF=TT parameter")
print("=" * 60)
# The BoE IADB uses a POST-based export — try direct CSV download URL
boe_csv = (
    f"https://www.bankofengland.co.uk/boeapps/iadb/fromshowcolumns.asp"
    f"?Travel=NIxSUx"
    f"&DAT=RNG&FD={fd}&FM={fm}&FY={fy}"
    f"&TD={td}&TM={tm}&TY={ty}"
    f"&CSVF=TT&C=IUMAAJNB&C=IUMAAJND&C=IUMAAJNJ&C=IUMAAJNT"
)
try:
    r = requests.get(boe_csv, timeout=TIMEOUT, headers=HEADERS)
    print(f"  Status: {r.status_code}  Content-Type: {r.headers.get('Content-Type','?')}")
    print(f"  Body (first 600):\n{r.text[:600]!r}")
except Exception as e:
    print(f"  ERROR: {e}")

# ── 3. Try the BoE's new statistics API (if it exists) ────────────────────
print()
print("=" * 60)
print("3. BoE statistics API variants")
print("=" * 60)
for url in [
    "https://www.bankofengland.co.uk/boeapps/iadb/api/v1/series/IUMAAJNB,IUMAAJND,IUMAAJNJ,IUMAAJNT/data?startdate=2026-10-01&enddate=2026-10-16",
    "https://www.bankofengland.co.uk/boeapps/iadb/api/v1/series/IUMAAJNB/data?recent=1",
    "https://www.bankofengland.co.uk/boeapps/iadb/api/v1/series?seriescode=IUMAAJNB",
]:
    print(f"  URL: {url}")
    try:
        r = requests.get(url, timeout=8, headers=HEADERS)
        print(f"  Status: {r.status_code}  Type: {r.headers.get('Content-Type','?')[:50]}")
        print(f"  Body: {r.text[:200]!r}")
    except Exception as e:
        print(f"  ERROR: {e}")
    print()

# ── 4. Try BoE yield curve direct Excel URL patterns ─────────────────────
print("=" * 60)
print("4. BoE yield curve — direct Excel/CSV download attempts")
print("=" * 60)
# BoE publishes 'fgshare' Excel files for nominal gilt curve
# The URL pattern is based on their known publication URL
for url in [
    # Nominal spot curve via direct file — try a few URL patterns
    "https://www.bankofengland.co.uk/statistics/yield-curves/fgshare16102026.xlsx",
    "https://www.bankofengland.co.uk/statistics/yield-curves/fgshare10.2026.xlsx",
    "https://www.bankofengland.co.uk/statistics/yield-curves/fgshareoct2026.xlsx",
    # BoE data portal CSV
    "https://www.bankofengland.co.uk/boeapps/iadb/fromshowcolumns.asp?Travel=NIxSUx&DAT=RNG&FD=1&FM=Oct&FY=2026&TD=16&TM=Oct&TY=2026&CSVF=TT&html.x=66&html.y=26&C=IUMAAJNB&C=IUMAAJNJ&Filter=N",
]:
    print(f"  URL: {url}")
    try:
        r = requests.get(url, timeout=8, headers=HEADERS)
        print(f"  Status: {r.status_code}  Content-Type: {r.headers.get('Content-Type','?')[:60]}")
        print(f"  Body: {r.text[:200]!r}")
    except Exception as e:
        print(f"  ERROR: {e}")
    print()

# ── 5. BoE statistics page — look for direct data file URLs ──────────────
print("=" * 60)
print("5. BoE yield curve stats page — scraping for file links")
print("=" * 60)
try:
    r = requests.get("https://www.bankofengland.co.uk/statistics/yield-curves", timeout=10, headers=HEADERS)
    # Look more broadly for any links containing 'fgshare' or 'yield'
    all_links = re.findall(r'(?:href|src)=["\']([^"\']+)["\']', r.text)
    data_links = [l for l in all_links if any(x in l.lower() for x in ['fgshare','yield','xls','csv','download','nominal'])]
    print(f"  Relevant links:\n" + "\n".join(f"    {l}" for l in data_links[:20]))
    # Also look for any JSON data embedded
    json_blobs = re.findall(r'\{[^{}]{100,500}\}', r.text)
    for b in json_blobs[:3]:
        if any(c in b for c in ['yield','gilt','rate','nominal']):
            print(f"  JSON blob: {b[:200]}")
except Exception as e:
    print(f"  ERROR: {e}")

# ── 6. Try BoE data download with pandas_datareader if available ──────────
print()
print("=" * 60)
print("6. pandas_datareader BoE support check")
print("=" * 60)
try:
    import pandas_datareader as pdr
    df = pdr.DataReader("IUMAAJNB", "bankofengland", start="2026-10-01", end="2026-10-16")
    print(f"  pandas_datareader BoE: SUCCESS\n{df.tail(5)}")
except ImportError:
    print("  pandas_datareader not installed")
except Exception as e:
    print(f"  pandas_datareader error: {e}")

print()
print("Done.")
