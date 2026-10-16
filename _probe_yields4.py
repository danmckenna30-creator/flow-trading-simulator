"""
Probe 4 — read the BoE nominal spot curve Excel and verify maturity column mapping.
Reference values (Trading Economics, 16 Oct 2026): 2Y=4.72%, 10Y=5.37%, 30Y=5.83%
DO NOT COMMIT.
"""
import requests, zipfile, io, pandas as pd

HEADERS = {"User-Agent": "Mozilla/5.0"}
URL = "https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/latest-yield-curve-data.zip"
FNAME = "GLC Nominal daily data current month.xlsx"
SHEET = "4. spot curve"

print(f"Downloading {URL} ...")
r = requests.get(URL, timeout=20, headers=HEADERS)
z = zipfile.ZipFile(io.BytesIO(r.content))
df_raw = pd.read_excel(io.BytesIO(z.read(FNAME)), sheet_name=SHEET, header=None)
print(f"Raw shape (no-header parse): {df_raw.shape}")
print(f"Row 0 (first row): {df_raw.iloc[0].tolist()}")
print(f"Row 1 (second row): {df_raw.iloc[1].tolist()[:15]}")
print(f"Row 2 (third row): {df_raw.iloc[2].tolist()[:5]}")
print()

# The header appears to be at row 0 with maturity labels
# Re-read with proper header
df = pd.read_excel(io.BytesIO(z.read(FNAME)), sheet_name=SHEET, header=1)
print(f"DataFrame shape (header=row1): {df.shape}")
print(f"Columns (first 10): {list(df.columns[:10])}")
print(f"Columns (last 5): {list(df.columns[-5:])}")
print()

# The first column should be dates
date_col = df.columns[0]
print(f"Date column name: '{date_col}'")

# Convert first column to datetime and set as index
df[date_col] = pd.to_datetime(df[date_col], errors='coerce')
df = df.dropna(subset=[date_col])
df = df.set_index(date_col)

print(f"Date range: {df.index.min()} to {df.index.max()}")
print(f"Number of rows: {len(df)}")
print(f"Number of maturity columns: {len(df.columns)}")
print()

# Print all column names to find maturity labels
print("All column names:")
for i, c in enumerate(df.columns):
    print(f"  Col {i}: {c!r}")

print()
# Print the last available row (most recent date)
last_row = df.iloc[-1]
print(f"Most recent date: {df.index[-1]}")
print(f"Values for all maturities:")
for i, (col, val) in enumerate(last_row.items()):
    if not pd.isna(val):
        print(f"  col[{i}] = {col!r}: {val:.4f}%")
