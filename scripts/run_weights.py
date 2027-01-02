"""Run the test of the new momentum weights and store the answer for the app.

    python scripts/run_weights.py

Uses the prices stored for the old rule's test, which stop at the end of 2014.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algo_lab import momentum, simple, weights  # noqa: E402
from terminal import feeds  # noqa: E402


def main():
    data = feeds.simple_prices()
    assert max(p.index[-1] for p in data.values()) <= momentum.BUILD_END and set(data) == set(momentum.MARKETS)
    build = weights.run(data)
    build["others"] = [{"slow": a, "quick": b, **{k: v for k, v in weights.run(data, a, b, sets=0).items() if k in ("trades", "won", "total", "ratio")}}
                       for a in weights.TRY_SLOW for b in weights.TRY_QUICK]
    (feeds.DATA / "weights_test.json").write_text(json.dumps({"build": build}, indent=1) + "\n")
    print(json.dumps(build, indent=1), simple.passed(build))


if __name__ == "__main__":
    main()
