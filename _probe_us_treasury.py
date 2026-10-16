"""
Probe US Treasury par yield curve feed.
Reference (15 Oct 2026): 2Y=4.77, 5Y=4.91, 10Y=5.10, 30Y=5.43
DO NOT COMMIT.
"""
import requests, xml.etree.ElementTree as ET

# Treasury XML feed – replace YYYYMM with the month we want
# Try both current month and prior month in case of lag
for yyyymm in ["202610", "202609"]:
    url = (
        "https://home.treasury.gov/resource-center/data-chart-center/"
        f"interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value={yyyymm}"
    )
    print(f"\n--- Trying {url} ---")
    try:
        r = requests.get(url, timeout=15)
        print(f"  Status: {r.status_code}  Content-Type: {r.headers.get('Content-Type','')}")
        print(f"  First 500 chars: {r.text[:500]!r}")

        if r.status_code == 200 and r.text.strip().startswith("<"):
            root = ET.fromstring(r.text)
            # Print namespace info
            print(f"  Root tag: {root.tag}")
            # Find all entries
            entries = list(root.iter())
            tags = sorted({e.tag.split('}')[-1] for e in entries})
            print(f"  Unique tags (no namespace): {tags[:30]}")

            # Try to find the last entry with yield data
            # Treasury XML uses m:properties with d:BC_2YEAR etc.
            # Namespace: m = http://schemas.microsoft.com/ado/2007/08/dataservices/metadata
            #            d = http://schemas.microsoft.com/ado/2007/08/dataservices
            ns = {
                "m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata",
                "d": "http://schemas.microsoft.com/ado/2007/08/dataservices",
            }
            props_all = root.findall(".//m:properties", ns)
            print(f"  Number of m:properties entries: {len(props_all)}")
            if props_all:
                last = props_all[-1]
                date_el   = last.find("d:NEW_DATE", ns)
                y2_el     = last.find("d:BC_2YEAR", ns)
                y5_el     = last.find("d:BC_5YEAR", ns)
                y10_el    = last.find("d:BC_10YEAR", ns)
                y30_el    = last.find("d:BC_30YEAR", ns)
                print(f"  Last entry date: {date_el.text if date_el is not None else 'N/A'}")
                print(f"  2Y: {y2_el.text if y2_el is not None else 'N/A'}")
                print(f"  5Y: {y5_el.text if y5_el is not None else 'N/A'}")
                print(f"  10Y: {y10_el.text if y10_el is not None else 'N/A'}")
                print(f"  30Y: {y30_el.text if y30_el is not None else 'N/A'}")
                print(f"\n  --- Validation against 15 Oct 2026 reference ---")
                ref = {"2Y": 4.77, "5Y": 4.91, "10Y": 5.10, "30Y": 5.43}
                live = {
                    "2Y":  float(y2_el.text)  if y2_el  is not None and y2_el.text  else None,
                    "5Y":  float(y5_el.text)  if y5_el  is not None and y5_el.text  else None,
                    "10Y": float(y10_el.text) if y10_el is not None and y10_el.text else None,
                    "30Y": float(y30_el.text) if y30_el is not None and y30_el.text else None,
                }
                for tenor, ref_val in ref.items():
                    lv = live.get(tenor)
                    if lv is not None:
                        diff = lv - ref_val
                        status = "OK" if abs(diff) < 0.15 else "LARGE GAP"
                        print(f"  {tenor}: live={lv:.3f}%  ref={ref_val:.2f}%  diff={diff:+.3f}%  {status}")
                    else:
                        print(f"  {tenor}: N/A")
            break
    except Exception as e:
        print(f"  ERROR: {e}")
