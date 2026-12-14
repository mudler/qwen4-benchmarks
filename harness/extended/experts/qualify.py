"""Audit the follow-up gather trials and summarize paired measurements."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from statistics import median

from analyze import LENGTHS, anomaly, guard, load, require, write_csv

ARMS = ("mixed-clean", "mixed-off", "mixed-gather")


def audit(raw):
    for trial in (*range(1, 7), "p4", "p8"):
        slots = 1 if isinstance(trial, int) else int(trial[1:])
        for arm in ARMS:
            name = f"{trial}-{arm}"
            peak = guard(raw, name)
            folder = raw / "runs" / name
            config = json.loads((folder / "config.json").read_text())
            cmd = config["command"]
            flags = {"LLAMA_LOCALAI_FP4_GATHER": "1"} if arm == "mixed-gather" else {}
            exe = "control" if arm == "mixed-clean" else "build"
            require(cmd[0] == exe + "/bin/llama-server" and config["env"] == flags, name)
            for flag, value in (("-m", "v2.gguf"), ("-np", str(slots)), ("-c", "32768"),
                                ("-b", "2048"), ("-ub", "2048"), ("-ctk", "f16"), ("-ctv", "f16"),
                                ("-fa", "on"), ("-lm", "none"), ("-lzm", "off"),
                                ("-ot", "per_layer_token_embd.weight=CPU")):
                require(cmd[cmd.index(flag) + 1] == value, name)
            require("-kvu" in cmd and "--no-repack" in cmd, name)
            log = (folder / "server.log").read_text(errors="replace")
            require(f"n_slots = {slots}, n_ctx_slot = 32768, kv_unified = 'true'" in log, name)
            require("offloaded 41/41 layers to GPU" in log, name)
            require("no implementations specified for speculative decoding" in log, name)
            require(("LocalAI FP4 gather enabled" in log) == (arm == "mixed-gather"), name)
            records = load(folder / "results.jsonl")
            require(len(records) == (12 if slots == 1 else 4), name)
            prompt_logs = re.findall(r"prompt eval time =\s+([0-9.]+) ms /\s+(\d+) tokens", log)
            prompt_api = []
            for i, record in enumerate(records):
                n, rep = LENGTHS[i // 4], i % 4
                require(record["pp"] == n and record["rep"] == rep, name)
                batch = record["values"]
                require(len(batch) == record["slots"] == slots, name)
                wall = max(v["end"] for v in batch) - min(v["start"] for v in batch)
                for k, v in enumerate(batch):
                    text = v["sample"].encode()
                    require(hashlib.sha256(text).hexdigest() == v["sha"], name)
                    require(v["start"] < v["first"] < v["last"] <= v["end"], name)
                    t = v["timings"]
                    require(t["predicted_n"] == v["usage"]["completion_tokens"] == v["n"], name)
                    prompt_api.append((t["prompt_n"], t["prompt_ms"]))
                    reason = anomaly(v["sample"], [])
                    if t["prompt_n"] != n or t["cache_n"] or v["usage"]["prompt_tokens"] != n:
                        reason = "prompt mismatch"
                    elif v["n"] != 128:
                        reason = "short output"
                    yield dict(trial=trial, arm=arm, slots=slots, prompt_tokens=n, rep=rep, request=k,
                               prompt_ms=t["prompt_ms"], prefill_tps=t["prompt_per_second"],
                               ttft_ms=1000 * (v["first"] - v["start"]),
                               decode_tps=(v["n"] - 1) / (v["last"] - v["first"]),
                               wall_s=wall, other_cpu_peak=peak, cached_tokens=t["cache_n"],
                               input_tokens=t["prompt_n"], output_tokens=v["n"], output_bytes=len(text),
                               output_sha256=v["sha"], anomaly=reason or "")
            observed = sorted((int(n), float(ms)) for ms, n in prompt_logs)
            require(len(observed) == len(prompt_api), name)
            for (n, v), (m, w) in zip(observed, sorted(prompt_api)):
                require(n == m and abs(v - w) < 0.006, name)


def summarize(rows, out):
    index = {(r["arm"],r["slots"],r["prompt_tokens"],r["trial"],r["rep"],r["request"]):r for r in rows}
    keys = [(s, n, t, i, k) for s in (1, 4, 8)
            for n in (LENGTHS if s == 1 else (512,))
            for t in (range(1,7) if s == 1 else (f"p{s}",))
            for i in range(4) for k in range(s)]
    require(len(rows) == len(index) == len(keys)*3, "trial count")
    for a in ARMS:
        require(all((a, *key) in index for key in keys), a)
    summary, contrasts = [], []
    for slots, n in ((1,512),(1,4096),(1,16384),(4,512),(8,512)):
        use = [key for key in keys if key[:2] == (slots,n) and key[3]]
        if any(index[a,*key]["anomaly"] for key in use for a in ARMS):
            continue
        def value(a,key,metric):
            row = index[a,*key]
            return 128*slots/row["wall_s"] if metric == "throughput_tps" else row[metric]
        trials = sorted({key[2] for key in use})
        for metric in ("prefill_tps","ttft_ms","decode_tps","throughput_tps"):
            items = [k for k in use if metric!="throughput_tps" or k[-1]==0]
            for a in ARMS:
                summary.append(dict(slots=slots,prompt_tokens=n,arm=a,metric=metric,samples=len(items),
                                    median=median(value(a,k,metric) for k in items)))
            for ref in ARMS[:2]:
                a = ARMS[2]
                ratios = [median(value(a,k,metric)/value(ref,k,metric) for k in items if k[2]==trial)
                          for trial in trials]
                same = sum(index[a,*k]["output_sha256"]==index[ref,*k]["output_sha256"] for k in use)
                contrasts.append(dict(slots=slots,prompt_tokens=n,reference=ref,metric=metric,
                                      same_outputs=same,outputs=len(use),trial_count=len(ratios),
                                      ratio=median(ratios),low=min(ratios),high=max(ratios),
                                      trial_ratios=" ".join(f"{r:.6f}" for r in ratios)))
    write_csv(out / "summary.csv", summary)
    write_csv(out / "contrasts.csv", contrasts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--raw", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    timings = args.out / "timings.jsonl"
    if args.raw:
        timings.write_text("".join(json.dumps(r)+"\n" for r in audit(args.raw)))
    summarize(load(timings),args.out)
