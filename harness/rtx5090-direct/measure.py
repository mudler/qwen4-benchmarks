"""Validate the RTX 5090 comparison and export paired request data."""

import ast
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gb10-holdout"))
from collect import check, lines, profile, rates, test_backend, trace, write


def resource_use(root, name, path):
    guard = json.loads((root / (name + "-guard.json")).read_text())
    check(guard["name"] == name and not guard["exit_status"], path)
    check(not guard["peak_other_gpu_processes"], path)
    peak = guard["peak_other_cpu_cores"]
    swap = max(r.get("VmSwap", 0) for r in lines(path / "mem.jsonl"))
    reads = sum(r["read"] for r in lines(path / "results.jsonl") if r["rep"])
    return dict(name=name, peak_other_cpu_cores=peak, peak_swap_kib=swap, measured_read_bytes=reads,
                clean=int(peak < 1 and swap == 0 and reads == 0))


def load(root, path, mode, kind, slots, lengths, rounds, isolate, *, probe=None, extra_sets=None):
    name = path.name
    config = json.loads((path / "config.json").read_text())
    tree = "build" if mode or isolate or probe is not None else "prior"
    libraries = ast.literal_eval((path / "library.txt").read_text())
    check(len(libraries) == 1 and Path(libraries[0]).parents[1].name == tree, path)
    cmd = [
        f"{tree}/bin/llama-server", "-m", "v2.gguf", "-ngl", "99", "-np", str(slots),
        "-c", "32768", "-fa", "on", "-b", "2048", "-ub", "2048", "-kvu",
        "-ctk", "f16", "-ctv", "f16", "--fit", "off", "--no-repack", "-ot",
        "per_layer_token_embd.weight=CPU", "--no-ui", "--port", "18221",
        "-lm", "none", "-lzm", "off", "-lv", "4",
    ]
    check(config["command"] == cmd, path)
    env = dict(config["env"])
    if probe is not None:
        check(env.pop("PROBE_DOWN") == str(probe), path)
    if isolate and not mode:
        check(env.pop("LLAMA_LOCALAI_DIRECT_PACK") == "0", path)
    if kind == "prof":
        check(env["LD_PRELOAD"] == "./cost.so", path)
        check(env["Q4_COST"].endswith(f"/runs/{name}/kernel.trace"), path)
        check(len(env) == 2, path)
    else:
        check(not env, path)
    guard = resource_use(root, name, path)
    rows = lines(path / "results.jsonl")
    expected = [(n, rep) for n in lengths for rep in range(rounds + 1)]
    check([(r["pp"], r["rep"]) for r in rows] == expected, path)
    warm = lines(path / "warm.jsonl") if (path / "warm.jsonl").exists() else []
    if extra_sets is not None:
        check([r["rep"] for r in warm] == [1, 2, 3] * (extra_sets if slots == 8 else 0), path)
    elif warm:
        check(slots == 8 and [r["rep"] for r in warm] == [1, 2, 3] * (2 if isolate else 1), path)
    for r in rows + warm:
        check(r["slots"] == len(r["values"]) == slots, path)
        for v in r["values"]:
            check(v["n"] == (512 if kind == "long" else 128), path)
            check(v["usage"]["prompt_tokens"] == v["timings"]["prompt_n"] == r["pp"], path)
            check(v["timings"]["cache_n"] == 0, path)
            check(hashlib.sha256(v["sample"].encode()).hexdigest() == v["sha"], path)
    if isolate and slots == 8:
        check(len(warm) == 6, path)
    return rows, guard, warm


def ordered(runs, letter, slots, lengths, kind):
    keys = [(temp, pp, i) for temp in (0, 0.65) for pp in lengths for i in range(slots)]
    pair = []
    for mode in (0, 1):
        path = runs / f"{mode}{letter}-p{slots}" / "ordered.jsonl"
        rows = lines(path)
        check([(r["temp"], r["pp"], r["index"]) for r in rows] == keys, path)
        for r in rows:
            check(r["tokens_evaluated"] == r["pp"], path)
            check(len(r["tokens"]) == r["tokens_predicted"] == 128, path)
        pair.append(rows)
    for a, b in zip(*pair):
        fields = ("seed", "top_k", "top_p", "min_p", "temperature", "repeat_penalty",
                  "presence_penalty", "frequency_penalty")
        for field in fields:
            check(a["generation_settings"][field] == b["generation_settings"][field], field)
        yield dict(kind=kind + "-" + letter, slots=slots, prompt=a["pp"], temp=a["temp"], index=a["index"],
                   same_slot=int(a["id_slot"] == b["id_slot"]), same_text=int(a["sha"] == b["sha"]),
                   same_ids=sum(x == y for x, y in zip(a["tokens"], b["tokens"])))


def concurrent_profile(path, mode, slots, bursts, grids):
    # The activity file contains selected kernels. Check the complete process
    # and each burst, including decode, without using it for latency.
    windows = [{"start": min(v["start"] for v in r["values"]),
                "first": max(v["end"] for v in r["values"])} for r in bursts]
    windows.append({"start": 0, "first": float("inf")})
    histogram = Counter()
    entries = trace(path / "kernel.trace.gz", windows, histogram)
    pack = Counter()
    for (name, dims), count in histogram.items():
        if "quantize_mmq_q8_1" in name:
            pack[int(dims[0])] += count
    for blocks, count in sorted(pack.items()):
        grids.append(dict(mode=mode, slots=slots, grid_x=blocks, launches=count))
    check(entries[-1][0]["route"] > 0, path)
    for i, (counts, _) in enumerate(entries):
        check(counts["direct"] == counts["zero"] and (mode or not counts["direct"]), path)
        yield dict(mode=mode, slots=slots, burst=i if i < len(bursts) else "whole",
                   **{k: counts[k] for k in ("route", "direct", "zero", "pack")})


def measure(root, out):
    check("v2.gguf: OK" in (root / "download.log").read_text(), root)
    runs = root / "runs"
    tests = [test_backend(root, mode) for mode in (0, 1)]
    cases = [
        ("prof", 1, [""], [4096, 16384], 1),
        ("timed", 1, "abcd", [4096, 16384], 3),
        ("timed", 4, "ab", [512], 3),
        ("timed", 8, "ab", [512], 3),
        ("long", 1, "cd", [4096], 2),
    ]
    isolate = (runs / "1-prof-p8").exists()
    if isolate:
        cases = [("prof", 4, [""], [512], 3), ("prof", 8, [""], [512], 3),
                 ("isolate", 8, "abcdef", [512], 6)]
    collect_pairs(root, out, cases, tests, isolate)


def collect_pairs(root, out, cases, tests, isolate=False, *, loader=load, profiler=profile):
    runs = root / "runs"
    requests, profiles, checks, contention, bursts = [], [], [], [], []
    grids = []
    for kind, slots, letters, lengths, rounds in cases:
        previous = {}
        for letter in letters:
            if letter in ("a", "b"):
                checks.extend(ordered(runs, letter, slots, lengths, kind))
            pair = []
            clean = True
            for mode in (0, 1):
                suffix = "" if kind in ("timed", "isolate") else "-" + kind
                name = f"{mode}{letter}{suffix}-p{slots}"
                old = root / "excluded" / name
                attempts = [(old, old / name)] if old.is_dir() else []
                first = root / "excluded" / "guard"
                if (first / name).is_dir():
                    attempts.insert(0, (first, first / name))
                attempts.append((root, runs / name))
                for attempt, (folder, path) in enumerate(attempts, start=1):
                    rows, guard, warm = loader(folder, path, mode, kind, slots, lengths, rounds, isolate)
                    final = int(attempt == len(attempts))
                    contention.append(dict(**guard, attempt=attempt, final=final))
                    if isolate and kind == "prof":
                        profiles.extend(concurrent_profile(path, mode, slots, warm + rows, grids))
                        continue
                    for j, r in enumerate(warm + rows):
                        phase = f"extra{j//3+1}" if j < len(warm) else ("timed" if r["rep"] else "warmup")
                        stats = [rates(r, i) for i in range(slots)]
                        bursts.append(dict(kind=kind, pair=letter, mode=mode, slots=slots,
                                           prompt=r["pp"], rep=r["rep"], attempt=attempt, phase=phase,
                                           final=final, clean=guard["clean"],
                                           **{k: round(median(v[k] for v in stats), 6) for k in stats[0]}))
                if isolate and kind == "prof":
                    continue
                pair.append(rows)
                clean = clean and bool(guard["clean"])
                if kind == "prof":
                    profiles.extend(profiler(runs / name, rows, mode))
            if isolate and kind == "prof":
                continue
            for a, b in zip(*pair):
                for i, (x, y) in enumerate(zip(a["values"], b["values"])):
                    key = (a["pp"], a["rep"], i)
                    row = dict(kind=kind, pair=letter, clean=int(clean), slots=slots, prompt=a["pp"],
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
    if grids:
        write(out / "grids.csv", grids)
    for name, rows in [("backend", tests), ("profile", profiles), ("ordered", checks),
                       ("contention", contention), ("attempts", bursts), ("requests", requests)]:
        if rows:
            write(out / (name + ".csv"), rows)


if __name__ == "__main__":
    if sys.argv[1] == "--check-launch":
        name = sys.argv[2]
        guard = resource_use(Path("."), name, Path("runs") / name)
        print(guard)
        sys.exit(0 if guard["clean"] else 3)
    measure(Path(sys.argv[1]), Path(sys.argv[2]))
