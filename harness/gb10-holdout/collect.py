"""Verify direct packing, then export holdout measurements without raw text."""

import ast
import gzip
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gb10-direct"))
from extract import MODEL, category, check, lines, write

KERNELS = ("gate", "pack", "route", "direct", "zero", "down")


def kernel(name, grid):
    if "localai_zero_skipped" in name:
        return "zero"
    if "mul_mat_q<(ggml_type)40, 64" in name and "(mmq_iter_order)0, true>" in name:
        return "direct"
    return category(name, grid)


def trace(file, requests, histogram=None, *, classify=kernel):
    opener = gzip.open if file.suffix == ".gz" else open
    names, anchors = {}, []
    with opener(file, "rt") as stream:
        for line in stream:
            check(not line.startswith("L "), file)
            if line.startswith("N "):
                _, key, name = line.split(" ", 2)
                names[key] = name
            if line.startswith("A "):
                _, device, host = line.split()
                anchors.append(int(host) - int(device))
    check(len(anchors) >= 2, file)
    offset = median(anchors)
    windows = [(v["start"], v["first"]) for v in requests] or [(0, float("inf"))]
    counts = [Counter() for _ in windows]
    durations = [Counter() for _ in windows]
    with opener(file, "rt") as stream:
        for line in stream:
            if not line.startswith("K "):
                continue
            _, stamp, ns, key, stream_id, grid, *dims = line.split()
            if histogram is not None:
                histogram[names[key].rstrip(), (grid, *dims)] += 1
            kind = classify(names[key], grid)
            if not kind:
                continue
            t = (int(stamp) + offset) / 1e9
            for i, (start, end) in enumerate(windows):
                if start <= t < end:
                    counts[i][kind] += 1
                    durations[i][kind] += int(ns)
    return list(zip(counts, durations))


def test_backend(root, mode):
    log = (root / f"test{mode}.log").read_text()
    for n in (2044, 2048):
        for case in ("active", "mixed", "masked", "zeros"):
            check(log.count(f"T={n} {case} rows={n * 8} OK") == 1, f"test{mode}")
    counts, _ = trace(root / "runs" / f"test{mode}.trace", [])[0]
    check(counts["direct"] == counts["zero"] == 8 * mode, counts)
    check(counts["down"] == counts["gate"] + counts["direct"] == 16, counts)
    return dict(mode=mode, passed=8, **{k: counts[k] for k in KERNELS})


def profile(path, rows, mode):
    events = trace(path / "kernel.trace.gz", [r["values"][0] for r in rows])
    for r, (counts, durations) in zip(rows, events):
        n = r["pp"] // 2048 * 39
        expected = [0, 0, n, n, n, n] if mode else [n, n, 2*n, 0, 0, n]
        check([counts[k] for k in KERNELS] == expected, path)
        yield dict(mode=mode, prompt=r["pp"], rep=r["rep"],
                   **{k: counts[k] for k in KERNELS},
                   **{k + "_ms": durations[k] / 1e6 for k in KERNELS})


def load(path, slots, lengths, rounds, kind, mode):
    config = json.loads((path / "config.json").read_text())
    env = {} if mode or kind == "master" else {"LLAMA_LOCALAI_DIRECT_PACK": "0"}
    if kind in ("prof", "fresh"):
        env.update(LD_PRELOAD="./cost.so", Q4_COST=f"runs/{path.name}/kernel.trace")
    tree = "enabled" if kind == "master" and mode else "build"
    if kind == "master":
        libraries = ast.literal_eval((path / "library.txt").read_text())
        check(len(libraries) == 1 and Path(libraries[0]).parents[1].name == tree, path)
    command = [
        f"{tree}/bin/llama-server", "-m", "v2.gguf", "-ngl", "99", "-np", str(slots),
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
        check(r["slots"] == len(r["values"]) == slots and r["read"] >= 0, path)
        for v in r["values"]:
            check(v["usage"]["prompt_tokens"] == r["pp"], path)
            check(v["n"] == (512 if kind == "long" else 128), path)
            check(v["timings"]["cache_n"] == 0 and v["timings"]["prompt_n"] == r["pp"], path)
            check(hashlib.sha256(v["sample"].encode()).hexdigest() == v["sha"], path)
    return rows


def ordered(runs, slots, lengths, kind):
    keys = [(temp, pp, i) for temp in (0, 0.65) for pp in lengths for i in range(slots)]
    pair = []
    for mode in (0, 1):
        suffix = "-fresh" if kind == "fresh" else ""
        path = runs / f"{mode}a{suffix}-p{slots}" / "ordered.jsonl"
        rows = lines(path)
        check([(r["temp"], r["pp"], r["index"]) for r in rows] == keys, path)
        for r in rows:
            check(r["tokens_evaluated"] == r["pp"] and len(r["tokens"]) == r["tokens_predicted"] == 128, path)
        pair.append(rows)
    for x, y in zip(*pair):
        yield dict(kind=kind, slots=slots, prompt=x["pp"], temp=x["temp"], index=x["index"],
                   same_slot=int(x["id_slot"] == y["id_slot"]), same_text=int(x["sha"] == y["sha"]),
                   same_ids=sum(a == b for a, b in zip(x["tokens"], y["tokens"])))


def rates(row, index):
    v = row["values"][index]
    return dict(prefill=v["timings"]["prompt_per_second"], ttft_ms=1000*v["ttft"],
                decode=(v["n"] - 1)/(v["last"] - v["first"]), aggregate=row["total"],
                read_bytes=row["read"])


def collect(root, out):
    check((root / "model.log").read_text().split()[0] == MODEL, root)
    runs = root / "runs"
    tests = [test_backend(root, mode) for mode in (0, 1)]
    requests, profiles, checks, fresh = [], [], [], []
    both = [4096, 16384]
    scenarios = [
        ("prof", 1, [""], both, 1),
        ("switch", 1, "abcd", both, 3),
        ("switch", 4, "ab", [512], 3),
        ("switch", 8, "ab", [512], 3),
        ("long", 1, "ab", [4096], 2),
        ("fresh", 4, "a", [512], 1),
        ("fresh", 8, "a", [512], 1),
        ("master", 1, "ab", both, 2),
    ]
    for kind, slots, labels, lengths, rounds in scenarios:
        previous = {}
        if kind in ("switch", "fresh"):
            checks.extend(ordered(runs, slots, lengths, kind))
        for letter in labels:
            pair = []
            for mode in (0, 1):
                suffix = "" if kind == "switch" else "-" + kind
                path = runs / f"{mode}{letter}{suffix}-p{slots}"
                rows = load(path, slots, lengths, rounds, kind, mode)
                pair.append(rows)
                if kind == "prof":
                    profiles.extend(profile(path, rows, mode))
                if kind == "fresh":
                    histogram = Counter()
                    counts, _ = trace(path / "kernel.trace.gz", [], histogram)[0]
                    digest = hashlib.sha256(repr(sorted(histogram.items())).encode()).hexdigest()
                    check(counts["direct"] == counts["zero"] and (mode or not counts["direct"]), path)
                    fresh.append(dict(slots=slots, mode=mode, launches=sum(histogram.values()),
                                      histogram_sha256=digest, **{k: counts[k] for k in KERNELS}))
            for a, b in zip(*pair):
                for i, (x, y) in enumerate(zip(a["values"], b["values"])):
                    key = (a["pp"], a["rep"], i)
                    row = dict(kind=kind, pair=letter, slots=slots, prompt=a["pp"],
                               rep=a["rep"], index=i, same_text=int(x["sha"] == y["sha"]))
                    for mode, record in enumerate((a, b)):
                        row.update({f"{k}_{mode}": round(v, 6) for k, v in rates(record, i).items()})
                        same = ""
                        if letter == "b":
                            same = int(previous[key][mode] == record["values"][i]["sha"])
                        row[f"repeat_{mode}"] = same
                    if letter == "a":
                        previous[key] = (x["sha"], y["sha"])
                    requests.append(row)
    out.mkdir(exist_ok=True)
    for name, rows in [("backend", tests), ("profile", profiles),
                       ("ordered", checks), ("requests", requests)]:
        write(out / (name + ".csv"), rows)
    if fresh:
        write(out / "fresh.csv", fresh)


if __name__ == "__main__":
    collect(Path(sys.argv[1]), Path(sys.argv[2]))
