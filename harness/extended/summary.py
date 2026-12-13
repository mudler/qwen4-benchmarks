"""Aggregate equal-work bursts from one or more request JSONL files."""
import argparse
import csv
import json
import math
import statistics
import sys
from collections import defaultdict

KEYS = "device engine weights mode interface prompt_tokens concurrency".split()
METRICS = "ttft_ms tpot_ms decode_tps prefill_tps throughput_tps".split()


def summarize(rows):
    groups = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        key = tuple(row[k] for k in KEYS)
        rep, index = row["rep"], row["request"]
        if rep == 0:
            continue
        if rep < 0 or not 0 <= index < key[-1]:
            raise ValueError(f"Invalid request or repetition in {key}")
        burst = groups[key][rep]
        if index in burst:
            raise ValueError(f"Duplicate request in {key}, repetition {rep}")
        burst[index] = row

    for key, reps in sorted(groups.items()):
        n, p = key[-2:]
        out = dict(zip(KEYS, key))
        out.update(reps=len(reps), completed=0, expected=p * len(reps), valid_reps=0)
        values = defaultdict(list)
        for burst in reps.values():
            rows = list(burst.values())
            out["completed"] += sum(row["status"] in ("ok", "short", "mismatch", "degenerate") for row in rows)
            if len(rows) != p or any(
                row["status"] != "ok" or row.get("cached_tokens")
                or row.get("input_tokens") != n or row.get("output_tokens") != 128
                for row in rows
            ):
                continue
            out["valid_reps"] += 1
            for metric in METRICS[:-1]:
                sample = [r.get(metric) for r in rows]
                if metric == "prefill_tps" and "burst_prompt_ms" in burst[0]:
                    times = burst[0]["burst_prompt_ms"]
                    if len(times) == p and all(ms > 0 and math.isfinite(ms) for ms in times):
                        sample = [n * 1000 / ms for ms in times]
                if all(v is not None and math.isfinite(v) and v > 0 for v in sample):
                    values[metric].append(statistics.median(sample))
            wall = {r.get("wall_s") for r in rows}
            if len(wall) == 1 and None not in wall:
                seconds = wall.pop()
                if seconds > 0 and math.isfinite(seconds):
                    values["throughput_tps"].append(128 * p / seconds)
        for metric in METRICS:
            sample = values[metric]
            valid = (len(sample) == out["reps"] == out["valid_reps"]
                     and len(reps) >= 3 and set(reps) == set(range(1, len(reps) + 1)))
            for suffix, fn in [("", statistics.median), ("_min", min), ("_max", max)]:
                out[metric + suffix] = round(fn(sample), 4) if valid else None
        yield out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requests", nargs="+", type=argparse.FileType("r"))
    args = parser.parse_args()
    rows = list(summarize(json.loads(line) for f in args.requests for line in f if line.strip()))
    if not rows:
        parser.error("No measured repetitions")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
