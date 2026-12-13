"""Compare each switch to both adjacent controls for the same prompts."""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from summary import METRICS, summarize

rows = [json.loads(line) for line in sys.stdin]
stats = {(r["mode"], r["prompt_tokens"]): r for r in summarize(rows)}
samples = defaultdict(dict)
for r in rows:
    if r["rep"]:
        if r["cached_tokens"] != 0:
            raise ValueError("Missing or nonzero prompt cache count")
        samples[r["mode"], r["prompt_tokens"]][r["rep"], r["request"]] = r["output_sha256"]

writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow([
    "switch", "prompt_tokens", "slots", "requests_per_arm",
    "off_a_equal_off_b", "on_equal_off_a", "on_equal_off_b", "all_three_equal",
    "metric", "off_a", "on", "off_b",
])
for n, p in ((512, 1), (4096, 1), (16384, 1), (512, 4), (512, 8)):
    keys = [(f"mmvq-timing-p{p}-{state}", n) for state in ("off-a", "on", "off-b")]
    a, b, c = (samples[k] for k in keys)
    expected = {(rep, i) for rep in range(1, 7) for i in range(p)}
    if not all(set(d) == expected for d in (a, b, c)):
        raise ValueError(f"Incomplete results at {n} tokens and {p} slots")
    prefix = [
        "MMVQ_GEOM" if p == 1 else "MOE_GROUP_SMALL", n, p, len(a),
        sum(a[k] == c[k] for k in a),
        sum(b[k] == a[k] for k in a),
        sum(b[k] == c[k] for k in a),
        sum(a[k] == b[k] == c[k] for k in a),
    ]
    for metric in METRICS:
        writer.writerow([*prefix, metric, *(stats[k][metric] for k in keys)])
