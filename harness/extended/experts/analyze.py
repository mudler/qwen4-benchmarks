"""Audit a single GPU's expert runs or regenerate paired results from timing records."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality import anomaly

LENGTHS = (512, 4096, 16384)
FLAGS = {"routes": "ROUTES", "gather": "GATHER", "bf16": "DOWN_BF16"}
ARMS = tuple(f"{model}-{mode}" for model in ("mixed", "down")
             for mode in ("clean", "off", *FLAGS) if (model, mode) != ("mixed", "bf16"))
FORMATS = ("mixed-clean", "down-clean")
ROUNDS = (1, 2, 3)


def require(condition, label):
    if not condition:
        raise ValueError(f"Check failed for {label}")


def load(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def write_csv(path, rows):
    with path.open("w") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


def guard(root, name):
    g = json.loads((root / (name + "-guard.json")).read_text())
    require(g["exit_status"] == g["peak_other_gpu_processes"] == 0, name)
    require(0 <= g["peak_other_cpu_cores"] < 1, name)
    return g["peak_other_cpu_cores"]


def run(root, arm, trial):
    name = f"{trial}-{arm}"
    peak = guard(root, name)
    folder = root / "runs" / name
    config = json.loads((folder / "config.json").read_text())
    cmd = config["command"]
    model, mode = arm.split("-")
    exe = "control" if mode == "clean" else "build"
    require(cmd[0] == exe + "/bin/llama-server", name)
    required = {"-m": "down.gguf" if model == "down" else "v2.gguf",
                "-b": "2048", "-ub": "2048", "-c": "32768", "-np": "1",
                "-fa": "on", "-ctk": "f16", "-ctv": "f16", "-ot": "per_layer_token_embd.weight=CPU",
                "-lm": "none", "-lzm": "off"}
    for flag, value in required.items():
        require(cmd[cmd.index(flag) + 1] == value, (name, flag))
    require("-kvu" in cmd and "--no-repack" in cmd, name)
    flags = {"LLAMA_LOCALAI_FP4_" + FLAGS[mode]: "1"} if mode in FLAGS else {}
    if trial == "trace":
        flags.update(LLAMA_LOCALAI_FP4_ROUTES_TRACE="1", LD_PRELOAD="./trace.so",
                     LLAMA_LOCALAI_MOE_STREAM_LOG="1")
    require(config["env"] == flags, (name, "switches"))
    log = (folder / "server.log").read_text(errors="replace")
    require("n_slots = 1, n_ctx_slot = 32768, kv_unified = 'true'" in log, name)
    for field in ("n_batch", "n_ubatch"):
        require(re.search(rf"llama_context: {field}\s+= 2048\b", log), (name, field))
    require("offloaded 41/41 layers to GPU" in log, (name, "offload"))
    require("no implementations specified for speculative decoding" in log, (name, "drafting"))
    return folder, log, peak


def output(v, n):
    t = v["timings"]
    require(v["usage"]["prompt_tokens"] == t["prompt_n"] == n and t["cache_n"] == 0, "fresh tokens")
    require(v["n"] == t["predicted_n"] == v["usage"]["completion_tokens"], "output count")
    require(hashlib.sha256(v["sample"].encode()).hexdigest() == v["sha"], "output digest")
    return dict(output_tokens=v["n"], output_sha256=v["sha"],
                anomaly=anomaly(v["sample"], []) or "")


def timings(root, device, arms):
    for trial in ROUNDS:
        for arm in arms:
            folder, log, peak = run(root, arm, trial)
            model_mib = float(re.search(r"CUDA0 model buffer size =\s+([0-9.]+) MiB", log)[1])
            records = load(folder / "results.jsonl")
            prompts = re.findall(r"prompt eval time =\s+([0-9.]+) ms /\s+(\d+) tokens", log)
            require(len(records) == len(prompts) == len(LENGTHS) * 4, folder)
            for i, record in enumerate(records):
                n, rep = LENGTHS[i // 4], i % 4
                require(record["pp"] == n and record["rep"] == rep and record["warmup"] == (rep == 0), folder)
                v, = record["values"]
                ms = v["timings"]["prompt_ms"]
                require(int(prompts[i][1]) == n and abs(float(prompts[i][0]) - ms) <= 0.006, folder)
                require(v["start"] < v["first"] < v["last"] <= v["end"], folder)
                require(abs(n * 1000 / ms - v["timings"]["prompt_per_second"]) < 1e-5, folder)
                yield dict(device=device, trial=trial, arm=arm, prompt_tokens=n, rep=rep,
                           prompt_ms=ms, prefill_tps=n * 1000 / ms, ttft_ms=1000 * (v["first"] - v["start"]),
                           decode_tps=(v["n"] - 1) / (v["last"] - v["first"]),
                           gpu_model_mib=model_mib, other_cpu_peak=peak, **output(v, n))


def summarize(rows, out, arms=ARMS):
    index = {(r["trial"], r["arm"], r["prompt_tokens"], r["rep"]): r for r in rows}
    keys = {(t, a, n, k) for t in ROUNDS for a in arms for n in LENGTHS for k in range(4)}
    require(set(index) == keys and len(rows) == len(keys), "trial coverage")
    require(len({r["device"] for r in rows}) == 1, "single device")
    summary, contrasts = [], []
    for n in LENGTHS:
        for arm in arms:
            records = [index[t, arm, n, i] for t in ROUNDS for i in (1, 2, 3)]
            require(all(r["output_tokens"] == 128 and not r["anomaly"] for r in records), (arm, n))
            summary.append(dict(prompt_tokens=n, arm=arm, samples=len(records),
                                **{k: median(r[k] for r in records)
                                   for k in ("prompt_ms", "prefill_tps", "ttft_ms", "decode_tps")}))
            model, mode = arm.split("-")
            references = []
            if mode != "clean":
                references.append(model + ("-clean" if mode == "off" else "-off"))
            if model == "down" and mode in ("clean", "off"):
                references.append("mixed-" + mode)
            for ref in references:
                pairs = [(r, index[r["trial"], ref, n, r["rep"]]) for r in records]
                same = sum(r["output_sha256"] == b["output_sha256"] for r, b in pairs)
                for metric in ("prefill_tps", "decode_tps"):
                    ratios = [median(r[metric] / b[metric] for r, b in pairs if r["trial"] == t)
                              for t in ROUNDS]
                    contrasts.append(dict(prompt_tokens=n, arm=arm, reference=ref, metric=metric,
                                          equal_outputs=same, pairs=len(records), trial1=ratios[0],
                                          trial2=ratios[1], trial3=ratios[2], speedup=median(ratios)))
    write_csv(out / "summary.csv", summary)
    write_csv(out / "contrasts.csv", contrasts)


def traces(root):
    for arm in ARMS:
        if arm.endswith("-clean"):
            continue
        folder, log, _ = run(root, arm, "trace")
        greedy, = load(folder / "results.jsonl")
        sampled = json.loads((folder / "seeded.json").read_text())
        sections = log.split("processing task,")
        require(len(sections) == 3, folder)
        for rep, v in enumerate([greedy["values"][0], sampled]):
            section = sections[rep + 1]
            kernels = re.findall(r"TRACE (.+)", section)
            mmq = [line for line in kernels if "_Z9mul_mat_qI" in line or "mul_mat_q<" in line]
            yield dict(arm=arm, rep=rep, temperature=0.7 if rep else 0, seed=1,
                       route_hits=section.count("LocalAI FP4 routes: hit"),
                       bf16_packs=sum("quantize_mmq_nvfp4IfLb0ELb1ELb1E" in s for s in kernels),
                       gather_enabled="LocalAI FP4 gather enabled" in log,
                       bf16_enabled="LocalAI FP4 down BF16 enabled" in log,
                       nvfp4_mmq=sum(bool(re.search(r"L9ggml_type40E|\(ggml_type\)40,", s)) for s in mmq),
                       q5k_mmq=sum(bool(re.search(r"L9ggml_type13E|\(ggml_type\)13,", s)) for s in mmq),
                       **output(v, 4096))


def checks(root):
    for mode in ("off", *FLAGS):
        guard(root, "checks/ops-" + mode)
        log = (root / f"checks/ops-{mode}.log").read_text(errors="replace")
        passed, total = map(int, re.search(r"(\d+)/(\d+) tests passed", log).groups())
        require(total > 0, mode)
        digest = ""
        if mode != "bf16":
            guard(root, "checks/routes-" + mode)
            binary = root / f"checks/{mode}.bin"
            if binary.exists():
                size = binary.stat().st_size
                digest = hashlib.sha256(binary.read_bytes()).hexdigest()
            else:
                def field(ext):
                    lines = (root / "checks" / ("routes." + ext)).read_text().splitlines()
                    value, = [line.split()[0] for line in lines if line.endswith("/" + binary.name)]
                    return value

                size = int(field("bytes"))
                digest = field("sha")
            require(size == 2 * 4 * 513 * 8 * 512 * 4 and re.fullmatch("[0-9a-f]{64}", digest), mode)
        yield dict(mode=mode, ops_passed=passed, ops_total=total, route_sha256=digest)


def quality(root):
    for base in ("mixed", "down"):
        guard(root, f"quality/{base}-{base}-off-save")
        for arm in (base + "-off", "down-off" if base == "mixed" else "down-bf16"):
            name = f"quality/{base}-{arm}-compare"
            guard(root, name)
            log = (root / (name + ".log")).read_text(errors="replace")
            require("computing over 4 chunks, n_ctx=2048" in log, name)

            def value(label):
                return float(re.search(label + r"\s*:\s*(-?[0-9.]+)", log)[1])

            yield dict(reference=base + "-off", arm=arm, positions=4 * 1023,
                       reference_ppl=value(r"Mean PPL\(base\)"), ppl=value(r"Mean PPL\(Q\)"),
                       mean_kl=value(r"Mean\s+KLD"), max_kl=value("Maximum KLD"),
                       same_top_percent=value("Same top p"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--timings", type=Path, help="published JSONL for one device")
    source.add_argument("--raw", type=Path, help="directory with runs, checks and quality logs")
    parser.add_argument("--device", choices=("gb10", "rtx5090"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--formats-only", action="store_true", help="use only the two clean arms")
    args = parser.parse_args()
    arms = FORMATS if args.formats_only else ARMS
    args.out.mkdir(exist_ok=True, parents=True)
    if args.timings:
        rows = load(args.timings)
    else:
        if not args.device:
            parser.error("--raw requires --device")
        rows = list(timings(args.raw, args.device, arms))
        if not args.formats_only:
            write_csv(args.out / "trace.csv", list(traces(args.raw)))
            write_csv(args.out / "checks.csv", list(checks(args.raw)))
            write_csv(args.out / "quality.csv", list(quality(args.raw)))
        with (args.out / "timings.jsonl").open("w") as out:
            for row in rows:
                print(json.dumps(row), file=out)
    summarize(rows, args.out, arms)


if __name__ == "__main__":
    main()
