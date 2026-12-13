"""Cross-check published counts and medians against per-request evidence."""
import argparse
from collections import defaultdict
import csv
from math import isclose
from pathlib import Path
from statistics import median


def key(row):
    return tuple(row[k] for k in ("rep", "draft", "cell", "arm"))


def verify(summary, requests):
    cases = defaultdict(list)
    with requests.open() as file:
        for record in csv.DictReader(file):
            if record["phase"] == "trace":
                cases[key(record)].append(record)
    with summary.open() as file:
        for row in csv.DictReader(file):
            trace = cases.pop(key(row), [])
            counts = dict(expected=len(trace), completed=sum(r["outcome"] == "ok" for r in trace),
                          at_cap=sum(int(r["at_cap"]) for r in trace),
                          loops=sum(int(r["loop"]) for r in trace))
            if any(int(row[k]) != v for k, v in counts.items()):
                raise ValueError(f"Different counts for {key(row)}")
            fields = ("ttft_ms", "tpot_ms", "latency_ms")
            if row["label"] != "matched":
                for r in [row, *trace]:
                    if any(r.get(k) for k in (*fields, "tok_s", "wall_s")):
                        raise ValueError(f"Unexpected timing for {key(row)}")
                continue
            if len({r["wall_s"] for r in trace}) != 1:
                raise ValueError(f"Different trace times for {key(row)}")
            metrics = {k: median(float(r[k]) for r in trace) for k in fields}
            metrics["tok_s"] = sum(int(r["output"]) for r in trace) / float(trace[0]["wall_s"])
            for name, value in metrics.items():
                if not isclose(value, float(row[name]), abs_tol=.00011):
                    raise ValueError(f"Different {name} for {key(row)}")
    if cases:
        raise ValueError("Missing summary rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("requests", type=Path)
    args = parser.parse_args()
    verify(args.summary, args.requests)
