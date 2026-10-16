"""
Throwaway verification script — DO NOT COMMIT.
Prints BEFORE vs AFTER values for the vol unit fix.
"""
import math

assets = {
    "S&P 500 (SPY)":      {"spread_bps": 0.5,  "daily_vol": 0.012},
    "EUR/USD":            {"spread_bps": 0.3,  "daily_vol": 0.006},
    "Natural Gas (NG=F)": {"spread_bps": 3.0,  "daily_vol": 0.035},
}

VOL_SPREAD_COEFF = 0.25
LATENCY_MS = 1000

def before(a):
    dv = a["daily_vol"]  # was called base_vol, treated as annualised in these formulas
    spread_floor = max(a["spread_bps"], dv / math.sqrt(252) * 10_000 * 0.20)
    vol_per_sec  = dv / math.sqrt(252 * 6.5 * 3600)
    drift_bps    = vol_per_sec * math.sqrt(LATENCY_MS / 1000) * 10_000
    mtm_vol_bps  = dv / math.sqrt(252 * 6.5 * 60) * 10_000
    return spread_floor, drift_bps, mtm_vol_bps

def after(a):
    dv = a["daily_vol"]
    per_min_bps  = dv / math.sqrt(390) * 10_000
    spread_floor = max(a["spread_bps"], VOL_SPREAD_COEFF * per_min_bps)
    vol_per_sec  = dv / math.sqrt(6.5 * 3600)
    drift_bps    = vol_per_sec * math.sqrt(LATENCY_MS / 1000) * 10_000
    mtm_vol_bps  = dv / math.sqrt(6.5 * 60) * 10_000
    return spread_floor, drift_bps, mtm_vol_bps

print(f"{'Asset':<22} {'Metric':<20} {'BEFORE':>10} {'AFTER':>10} {'Ratio':>8}")
print("-" * 74)
for name, a in assets.items():
    b = before(a)
    af = after(a)
    labels = ["Spread floor (bps)", "Drift @1000ms (bps)", "1-min MTM vol (bps)"]
    for i, lbl in enumerate(labels):
        ratio = af[i] / b[i] if b[i] else float("inf")
        print(f"{name if i==0 else '':<22} {lbl:<20} {b[i]:>10.4f} {af[i]:>10.4f} {ratio:>8.2f}x")
    print()
