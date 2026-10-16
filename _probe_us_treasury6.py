"""
Probe 6 — FRED public CSV download (no API key) and any other remaining options.
Reference (15 Oct 2026): 2Y=4.77, 5Y=4.91, 10Y=5.10, 30Y=5.43
DO NOT COMMIT.
"""
import requests, io
import pandas as pd

REF = {"2Y": 4.77, "5Y": 4.91, "10Y": 5.10, "30Y": 5.43}

print("=== 1. FRED public graph CSV (no API key) ===")
# FRED graph CSV download endpoint — returns last N observations
for series, tenor in [("DGS2","2Y"), ("DGS5","5Y"), ("DGS10","10Y"), ("DGS30","30Y")]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
    try:
        r = requests.get(url, timeout=10)
        print(f"  {series}: status={r.status_code}  content-type={r.headers.get('Content-Type','')}")
        if r.status_code == 200:
            df = pd.read_csv(io.StringIO(r.text))
            print(f"    Columns: {df.columns.tolist()}")
            print(f"    Shape: {df.shape}")
            print(f"    Last 3 rows:\n{df.tail(3).to_string()}")
            df.columns = ["date", "value"]
            df = df[df["value"] != "."].copy()
            df["value"] = pd.to_numeric(df["value"])
            df["date"] = pd.to_datetime(df["date"])
            last = df.iloc[-1]
            diff = last["value"] - REF[tenor]
            print(f"    → {tenor}: {last['value']:.3f}%  date={last['date'].date()}  diff={diff:+.3f}%  {'OK' if abs(diff)<0.15 else 'LARGE GAP'}")
        print()
    except Exception as e:
        print(f"  {series}: ERROR {e}\n")

print("\n=== 2. CBOE current values (for reference) ===")
import yfinance as yf
for ticker, tenor in [("^FVX","5Y"),("^TNX","10Y"),("^TYX","30Y")]:
    h = yf.Ticker(ticker).history(period="2d")
    if not h.empty:
        val = h["Close"].iloc[-1]
        print(f"  {ticker} ({tenor}): {val:.3f}%  date={h.index[-1].date()}")
