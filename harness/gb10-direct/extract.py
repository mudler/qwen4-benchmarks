"""Validate a replay and export paired burst metrics and single-stream traces."""

import csv
import gzip
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

MODEL = "d909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50"
KERNELS = ("gate", "pack", "route", "direct", "down")


def lines(file):
    return [json.loads(line) for line in file.read_text().splitlines()]


def check(ok, where):
    if not ok:
        raise ValueError(f"Unexpected data in {where}")


def load(path, slots, lengths, rounds):
    config = json.loads((path / "config.json").read_text())
    mode = path.name[0]
    env = {"PROBE_PACK": mode}
    if "prof" in path.name:
        env.update(LD_PRELOAD="./cost.so", Q4_COST=f"runs/{path.name}/kernel.trace")
    if mode == "2":
        env.update(GGML_CUDA_DISABLE_GRAPHS="1")
    command = [
        "build/bin/llama-server", "-m", "v2.gguf", "-ngl", "99", "-np", str(slots),
        "-c", "32768", "-fa", "on", "-b", "2048", "-ub", "2048", "-kvu",
        "-ctk", "f16", "-ctv", "f16", "--fit", "off", "--no-repack", "-ot",
        "per_layer_token_embd.weight=CPU", "--no-ui", "--port", "18221",
    ]
    check(config["env"] == env and config["command"] == command, path)
    mem = lines(path / "mem.jsonl")
    check(mem and max(row.get("VmSwap", 0) for row in mem) == 0, path)
    rows = lines(path / "results.jsonl")
    expected = [(n, rep) for n in lengths for rep in range(rounds + 1)]
    check([(r["pp"], r["rep"]) for r in rows] == expected, path)
    for r in rows:
        check(r["slots"] == len(r["values"]) == slots and r["read"] == 0, path)
        for v in r["values"]:
            check(v["usage"]["prompt_tokens"] == r["pp"] and v["n"] == 128, path)
            check(hashlib.sha256(v["sample"].encode()).hexdigest() == v["sha"], path)
            check(v["timings"]["cache_n"] == 0 and v["timings"]["prompt_n"] == r["pp"], path)
    return rows


def category(name, grid):
    if "direct_mmq" in name:
        return "direct"
    if "mul_mat_q<(ggml_type)40, 64" in name:
        return "gate"
    if "mul_mat_q<(ggml_type)13, 64" in name:
        return "down"
    if "quantize_mmq_q8_1" in name and grid in ("16384", "16352"):
        return "pack"
    if "mm_ids_helper" in name:
        return "route"
    return None


def profile(path, rows):
    file = path / "kernel.trace.gz"
    anchors, names = [], {}
    with gzip.open(file, "rt") as trace:
        for line in trace:
            check(not line.startswith("L "), file)
            if line.startswith("A "):
                _, device, host = line.split()
                anchors.append(int(host) - int(device))
            if line.startswith("N "):
                _, key, name = line.split(" ", 2)
                names[key] = name
    offset = median(anchors)
    windows = [(r["values"][0]["start"], r["values"][0]["first"]) for r in rows]
    counts = [Counter() for _ in windows]
    durations = [Counter() for _ in windows]
    with gzip.open(file, "rt") as trace:
        for line in trace:
            if not line.startswith("K "):
                continue
            _, stamp, ns, key, stream, grid, *_ = line.split()
            kind = category(names[key], grid)
            if not kind:
                continue
            t = (int(stamp) + offset) / 1e9
            for i, (start, end) in enumerate(windows):
                if start <= t < end:
                    counts[i][kind] += 1
                    durations[i][kind] += int(ns)
    mode = int(path.name[0])
    for r, count, duration in zip(rows, counts, durations):
        n = r["pp"] // 2048 * 39
        expected = [0, 0, n, n, n] if mode else [n, n, 2*n, 0, n]
        check([count[k] for k in KERNELS] == expected, file)
        yield dict(mode=mode, prompt=r["pp"], rep=r["rep"], **{k: count[k] for k in KERNELS},
                   **{k + "_ms": round(duration[k]/1e6, 6) for k in KERNELS})


def rates(row):
    values = row["values"]
    return dict(prefill=median(v["timings"]["prompt_per_second"] for v in values),
                ttft_ms=1000 * median(v["ttft"] for v in values),
                decode=median((v["n"]-1)/(v["last"]-v["first"]) for v in values),
                aggregate=row["total"])


def write(file, rows):
    with file.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def extract(root, out):
    check((root / "model.log").read_text().split()[0] == MODEL, root)
    runs = root / "runs"
    shadow = runs / "2shadow-p1"
    load(shadow, 1, [4096], 0)
    log = (shadow / "server.log").read_text()
    checks = []
    check(log.count("PACK verify") == 78, shadow)
    for tokens, size in [(2044, 9418752), (2048, 9437184)]:
        count = log.count(f"PACK verify OK T={tokens} bytes={size}\n")
        check(count == 39, shadow)
        checks.append(dict(tokens=tokens, bytes_per_comparison=size, matched=count))
    traces, bursts, repeats = [], [], []
    previous = {}
    for slots, labels, rounds in [(1, ["-prof", "-seeded"], 1), (1, "abc", 2),
                                  (4, "ab", 3), (8, "ab", 3)]:
        lengths = [4096, 16384] if slots == 1 else [512]
        for label in labels:
            pair = []
            for mode in (0, 1):
                path = runs / f"{mode}{label}-p{slots}"
                rows = load(path, slots, lengths, rounds)
                pair.append(rows)
                if slots > 1:
                    if label == "a":
                        previous[slots, mode] = rows
                    else:
                        for a, b in zip(previous[slots, mode], rows):
                            count = sum(x["sha"] == y["sha"] for x, y in zip(a["values"], b["values"]))
                            repeats.append(dict(slots=slots, mode=mode, rep=a["rep"], matches=count))
                if label == "-prof":
                    traces.extend(profile(path, rows))
            for base, test in zip(*pair):
                matches = sum(v["sha"] == w["sha"]
                              for v, w in zip(base["values"], test["values"]))
                row = dict(pair=label.lstrip("-"), slots=slots, prompt=base["pp"],
                           rep=base["rep"], matches=matches)
                for mode, record in enumerate((base, test)):
                    row.update({f"{key}_{mode}": round(value, 6)
                                for key, value in rates(record).items()})
                bursts.append(row)
    out.mkdir(exist_ok=True)
    write(out / "repeats.csv", repeats)
    write(out / "shadow.csv", checks)
    write(out / "profile.csv", traces)
    write(out / "bursts.csv", bursts)


if __name__ == "__main__":
    extract(Path(sys.argv[1]), Path(sys.argv[2]))
