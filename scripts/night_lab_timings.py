"""LGM-measured lab timings from night receipts (lgm.automation.night_receipt JSON).

  python scripts/night_lab_timings.py examples/controller-nights/smoke-*.json

Prints n, p50, p95, min and max for fork_ms, ready_ms and destroy_ms over every lab in
every receipt, plus whole-night seconds. Percentiles interpolate linearly between ranks.
"""

import json
import sys
from datetime import datetime

FIELDS = ("fork_ms", "ready_ms", "destroy_ms")


def pct(values, p):
    ordered = sorted(values)
    rank = (len(ordered) - 1) * p
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def summary(paths):
    samples = {field: [] for field in FIELDS}
    nights = []
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            receipt = json.load(handle)
        for lab in receipt["investigation"]["labs"]:
            if not lab.get("policy_inherited"):
                raise SystemExit(f"{path}: {lab['lab']} did not inherit the policy")
            for field in FIELDS:
                if isinstance(lab.get(field), (int, float)):
                    samples[field].append(lab[field])
        started = datetime.fromisoformat(receipt["created_at"])
        finished = datetime.fromisoformat(receipt["finished_at_ist"])
        nights.append((finished - started).total_seconds())
    samples["night_s"] = nights
    return {
        name: {
            "n": len(values),
            "p50": round(pct(values, 0.5)),
            "p95": round(pct(values, 0.95)),
            "min": round(min(values)),
            "max": round(max(values)),
        }
        for name, values in samples.items()
        if values
    }


assert pct([1, 2, 3, 4, 5], 0.5) == 3 and pct([0, 10], 0.95) == 9.5

if __name__ == "__main__":
    print(json.dumps(summary(sys.argv[1:]), indent=1))
