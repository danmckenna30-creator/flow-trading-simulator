"""
Final verification of new get_yield_curve() using FRED CSV.
Reference (15 Oct 2026): 2Y=4.77, 5Y=4.91, 10Y=5.10, 30Y=5.43
DO NOT COMMIT.
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import unittest.mock as mock, importlib, market_data

with mock.patch("streamlit.cache_data", lambda **kw: (lambda f: f)):
    importlib.reload(market_data)
    us = market_data.get_yield_curve()
    uk = market_data.get_uk_yield_curve()

REF_US = {"2Y": 4.77, "5Y": 4.91, "10Y": 5.10, "30Y": 5.43}

print("=== US Treasury curve (FRED DGS series) ===")
for k, v in us.items():
    if k != "source":
        ref = REF_US.get(k, 0)
        diff = v - ref
        print(f"  {k}: {v:.3f}%  ref={ref:.2f}%  diff={diff:+.3f}%  {'OK' if abs(diff)<0.15 else 'LARGE GAP'}")
print(f"  source: {us['source']}")

print()
print("=== UK Gilt curve ===")
for k, v in uk.items():
    if k != "source":
        print(f"  {k}: {v:.3f}%")
print(f"  source: {uk['source']}")

print()
print("=== Computed spreads ===")
us_2s10s = us["10Y"] - us["2Y"]
uk_2s10s = uk["10Y"] - uk["2Y"]
print(f"  US 2s10s: {us_2s10s:+.3f}%  (expected ~+0.33%)")
print(f"  UK 2s10s: {uk_2s10s:+.3f}%")
