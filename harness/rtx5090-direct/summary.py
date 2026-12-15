"""Report clean paired results and keep all attempts in a separate comparison."""

import csv
import sys
from pathlib import Path
from statistics import median


def groups(rows, *keys):
    result = {}
    for row in rows:
        result.setdefault(tuple(row[key] for key in keys), []).append(row)
    return result


def compare(rows, label):
    by_arm = groups(rows, "pair", "rep", "attempt", "phase")
    pairs = [sorted(v, key=lambda x: x["mode"]) for v in by_arm.values() if len(v) == 2]
    print(label, len(pairs), "burst pairs")
    if not pairs:
        return
    for metric in ("prefill", "ttft_ms", "decode", "aggregate"):
        a = [float(x[metric]) for x, _ in pairs]
        b = [float(y[metric]) for _, y in pairs]
        delta = [100 * (y/x - 1) for x, y in zip(a, b)]
        wins = sum(d < 0 if metric == "ttft_ms" else d > 0 for d in delta)
        print(f"  {metric:<10} {median(a):.2f} -> {median(b):.2f} {median(delta):+.2f}% "
              f"[{min(delta):+.2f}, {max(delta):+.2f}] faster in {wins}/{len(delta)}")


def summary(directory):
    def read(name):
        with (directory / name).open() as file:
            return list(csv.DictReader(file))

    cases = groups(read("attempts.csv"), "kind", "slots", "prompt")
    for key, rows in cases.items():
        if key[0] == "prof":
            continue
        print(*key)
        timed = [r for r in rows if r["phase"] == "timed"]
        final = [dict(r, attempt="final") for r in timed if int(r["final"])]
        clean = [r for r in final if int(r["clean"])]
        compare(clean, "clean")
        if key[0] == "isolate":
            for (letter,), group in groups(clean, "pair").items():
                compare(group, "  clean launch " + letter)
        extra = [r for r in rows if r["phase"].startswith("extra")]
        if key[1] == "8":
            compare(rows, "all matching bursts including every warmup")
            for mode in ("0", "1"):
                reads = sum(int(float(r["read_bytes"])) for r in rows if r["mode"] == mode)
                print(f"  mode {mode} including all warmups read bytes {reads}")
        if extra:
            compare(extra, "extra warmups only")
            compare(extra + timed, "extra warmups and timed bursts")
            for mode in ("0", "1"):
                reads = sum(int(float(r["read_bytes"])) for r in extra if r["mode"] == mode)
                print(f"  mode {mode} extra warmup read bytes {reads}")
        if len(clean) != len(timed):
            compare(final, "final attempts including reads")
            compare(timed, "all matched attempts")
            arms = [[r for r in timed if r["mode"] == m] for m in "01"]
            for mode, arm in enumerate(arms):
                reads = sum(int(float(r["read_bytes"])) for r in arm)
                print(f"  mode {mode} including unmatched attempts, {len(arm)} bursts, {reads} read bytes")
            for metric in ("prefill", "ttft_ms", "decode", "aggregate"):
                a, b = [median(float(r[metric]) for r in arm) for arm in arms]
                print(f"  unpaired {metric} {a:.2f} -> {b:.2f} {100*(b/a - 1):+.2f}%")

    for key, rows in groups(read("requests.csv"), "kind", "slots", "prompt").items():
        count = sum(int(r["same_text"]) for r in rows)
        print("final text including warmups", *key, f"{count}/{len(rows)}")
        for mode in ("0", "1"):
            repeat = [int(r["repeat_" + mode]) for r in rows if r["repeat_" + mode]]
            if repeat:
                print(f"  repeats in mode {mode} {sum(repeat)}/{len(repeat)}")
    for key, rows in groups(read("ordered.csv"), "kind", "slots", "temp", "same_slot").items():
        text = sum(int(r["same_text"]) for r in rows)
        tokens = sum(int(r["same_ids"]) for r in rows)
        print("ordered pair, slots, temperature, same slot", *key,
              f"text {text}/{len(rows)} IDs {tokens}/{128 * len(rows)}")


if __name__ == "__main__":
    summary(Path(sys.argv[1]))
