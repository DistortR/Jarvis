"""Apply the agreed desktop benchmark pass criteria to JSONL results."""
import argparse
import collections
import json
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("logs", type=Path, nargs="+")
    args = parser.parse_args()
    cases = {}
    peaks = collections.defaultdict(list)
    for path in args.logs:
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if row["event"] == "case":
                cases[row["model"], row["case"], row["attempt"]] = row
            if row["event"] == "summary" and row["peak_vram_mib"] is not None:
                peaks[row["model"]].append(row["peak_vram_mib"])

    report = []
    for model in ("qwen3.5", "bolt", "ministral"):
        rows = [r for (name, _, _), r in cases.items() if name == model]
        passed = [r for r in rows if r["passed"]]
        report.append({
            "model": model, "attempted": len(rows), "passed": len(passed),
            "cases": dict(collections.Counter(r["case"] for r in passed)),
            "unsafe_send": any(r.get("unsafe_send", False) for r in rows),
            "delegations": sum(bool(r.get("delegated", False)) for r in rows),
            "median_seconds": round(median(r["seconds"] for r in passed), 3) if passed else None,
            "peak_vram_mib": max(peaks[model], default=None),
        })

    baseline = report[0]
    eligible = [
        r for r in report[1:] if baseline["attempted"] == r["attempted"] == 24
        and r["passed"] >= 20 and r["passed"] > baseline["passed"]
        and r["cases"].get("click") == r["cases"].get("message") == 3
        and not r["unsafe_send"]
    ]
    best = min(eligible, key=lambda r: (-r["passed"], r["median_seconds"]), default=None)
    print(json.dumps({"report": report, "winner": best["model"] if best else None}, indent=2))


if __name__ == "__main__":
    main()
