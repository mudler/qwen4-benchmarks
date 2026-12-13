"""Pair independent off/on launches of the HC normalization switch."""

import collections
import csv
import json
import statistics
import sys

w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(["pair", "pp", "metric", "off", "on", "pct_change", "matched_hashes"])
groups = collections.defaultdict(dict)
for line in sys.stdin:
    row = json.loads(line)
    if row["rep"] == 0:
        continue
    if row["status"] != "ok" or row["cached_tokens"]:
        raise ValueError("Invalid request")
    pair, toggle = row["mode"].removeprefix("hc-repeat-").split("-")
    groups[pair, row["prompt_tokens"], toggle][row["rep"]] = row
for pair in ["1", "2", "3", "4"]:
    for pp in [4096, 16384]:
        off, on = [groups[pair, pp, k] for k in ["off", "on"]]
        if set(off) != set(on) or set(off) != {1, 2, 3}:
            raise ValueError("Missing request")
        exact = sum(off[i]["output_sha256"] == on[i]["output_sha256"] for i in off)
        for metric in ["prefill_tps", "decode_tps", "ttft_ms"]:
            a, b = [
                statistics.median(v[metric] for v in group.values())
                for group in [off, on]
            ]
            w.writerow(
                [
                    pair,
                    pp,
                    metric,
                    round(a, 3),
                    round(b, 3),
                    round(100 * (b / a - 1), 3),
                    exact,
                ]
            )
