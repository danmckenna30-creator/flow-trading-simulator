"""
Final verification — calls the new get_uk_yield_curve() and get_yield_curve().
DO NOT COMMIT.
Reference (Trading Economics, 16 Oct 2026): UK 2Y=4.72, 10Y=5.37, 30Y=5.83
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

# Bypass st.cache_data for direct testing
import streamlit as st
import unittest.mock as mock

with mock.patch("streamlit.cache_data", lambda **kw: (lambda f: f)):
    import importlib, market_data
    importlib.reload(market_data)
    uk = market_data.get_uk_yield_curve()
    us = market_data.get_yield_curve()

print("=== US Treasury curve ===")
for k, v in us.items():
    if k != "source":
        print(f"  {k}: {v:.3f}%")
print(f"  source: {us['source']}")

print()
print("=== UK Gilt curve (new BoE source) ===")
for k, v in uk.items():
    if k != "source":
        print(f"  {k}: {v:.3f}%")
print(f"  source: {uk['source']}")

print()
print("=== Validation against reference (16 Oct 2026) ===")
ref = {"2Y": 4.72, "10Y": 5.37, "30Y": 5.83}
for tenor, ref_val in ref.items():
    live_val = uk.get(tenor)
    if live_val is not None:
        diff = live_val - ref_val
        print(f"  UK {tenor}: live={live_val:.3f}%  ref={ref_val:.2f}%  diff={diff:+.3f}%  {'OK' if abs(diff) < 0.15 else 'LARGE GAP'}")
    else:
        print(f"  UK {tenor}: None (fallback active)")
