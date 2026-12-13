"""Compare each CUDA setting with both reference launches."""

import csv
import json
import sys
from collections import defaultdict
from statistics import median

data = defaultdict(dict)
for line in sys.stdin:
    row = json.loads(line)
    if row["rep"] > 0:
        data[row["mode"].removeprefix("switch-"), row["prompt_tokens"]][row["rep"]] = (
            row
        )

w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(
    [
        "candidate",
        "prompt_tokens",
        "metric",
        "control_before",
        "candidate_median",
        "control_after",
        "candidate_min",
        "candidate_max",
        "hashes_equal_both",
        "beats_both_measured_medians",
    ]
)
for test, before, after in [
    ("order", "baseline-a", "baseline-b"),
    ("hc", "baseline-a", "baseline-b"),
    ("inclusive-a", "baseline-b", "baseline-c"),
    ("split", "inclusive-a", "inclusive-b"),
    ("inclusive-b", "baseline-b", "baseline-c"),
    ("pdl-off", "baseline-b", "baseline-c"),
]:
    for pp in [512, 4096, 16384]:
        controls = [data[label, pp] for label in [before, test, after]]
        if any(set(c) != set(range(1, 7)) for c in controls):
            raise ValueError(f"Incomplete controls for {test} at {pp}")
        if any(
            row["status"] != "ok" or row["cached_tokens"]
            for c in controls
            for row in c.values()
        ):
            continue  # Suppress the whole cell if a sample fails.
        exact = sum(
            len({c[i]["output_sha256"] for c in controls}) == 1 for i in controls[0]
        )
        for metric in ["prefill_tps", "decode_tps"]:
            a, b, c = [[r[metric] for r in run.values()] for run in controls]
            w.writerow(
                [
                    test,
                    pp,
                    metric,
                    *[round(median(v), 3) for v in [a, b, c]],
                    round(min(b), 3),
                    round(max(b), 3),
                    exact,
                    int(median(b) > max(median(a), median(c))),
                ]
            )
