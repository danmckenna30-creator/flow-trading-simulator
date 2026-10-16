"""
Probe 3 — download BoE latest-yield-curve-data.zip and inspect contents.
DO NOT COMMIT.
"""
import requests
import zipfile
import io
import os
import pandas as pd

TIMEOUT = 20
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
BASE = "https://www.bankofengland.co.uk"

urls = {
    "latest": f"{BASE}/-/media/boe/files/statistics/yield-curves/latest-yield-curve-data.zip",
    "glcnom_daily": f"{BASE}/-/media/boe/files/statistics/yield-curves/glcnominalddata.zip",
}

for label, url in urls.items():
    print("=" * 60)
    print(f"{label}: {url}")
    print("=" * 60)
    try:
        r = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
        print(f"  Status: {r.status_code}  Content-Type: {r.headers.get('Content-Type','?')}")
        print(f"  Content-Length: {r.headers.get('Content-Length', 'unknown')} bytes")

        if r.status_code != 200:
            print(f"  NOT OK — body: {r.text[:200]!r}")
            continue

        # Try to open as ZIP
        z = zipfile.ZipFile(io.BytesIO(r.content))
        names = z.namelist()
        print(f"  ZIP contains {len(names)} file(s):")
        for n in names:
            info = z.getinfo(n)
            print(f"    {n}  ({info.file_size:,} bytes)")

        # For each file, try to read it
        for name in names:
            print(f"\n  --- Reading {name} ---")
            ext = os.path.splitext(name)[1].lower()
            try:
                content = z.read(name)
                if ext in ('.xlsx', '.xls'):
                    df = pd.read_excel(io.BytesIO(content), sheet_name=None)
                    print(f"  Sheets: {list(df.keys())}")
                    for sheet_name, sheet_df in df.items():
                        print(f"    Sheet '{sheet_name}': shape={sheet_df.shape}")
                        print(f"    Columns (first 10): {list(sheet_df.columns[:10])}")
                        print(f"    Last 3 rows:\n{sheet_df.tail(3)}")
                        print()
                elif ext == '.csv':
                    df = pd.read_csv(io.BytesIO(content))
                    print(f"    shape={df.shape}")
                    print(f"    Columns: {list(df.columns[:10])}")
                    print(f"    Last 3 rows:\n{df.tail(3)}")
                else:
                    # Try CSV anyway
                    try:
                        df = pd.read_csv(io.BytesIO(content))
                        print(f"    Parsed as CSV: shape={df.shape}")
                        print(f"    Columns: {list(df.columns[:10])}")
                        print(f"    Last 3 rows:\n{df.tail(3)}")
                    except:
                        print(f"    Raw (first 300 chars): {content[:300]!r}")
            except Exception as e:
                print(f"    Read error: {e}")

    except Exception as e:
        print(f"  ERROR: {e}")
    print()
