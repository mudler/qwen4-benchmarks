"""Audit Qwen4 one-slot MTP and baseline measurements and regenerate the summary."""
import argparse
import csv
import hashlib
import itertools
import json
import re
import statistics
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def export(raw):
    for trial, engine, mode in itertools.product((1, 2, 3), ("patched", "stock"), ("off", "mtp")):
        name = f"{trial}-{engine}-{mode}"
        run = raw / "runs" / name
        guard = load(raw / f"{name}-guard.json")
        assert guard["exit_status"] == guard["peak_other_gpu_processes"] == 0
        assert guard["peak_other_cpu_cores"] < 1
        config = load(run / "config.json")
        cmd = config["command"]
        assert ("--spec-type" in cmd) == (mode == "mtp")
        assert cmd[0] == ("native" if engine == "stock" else "build") + "/bin/llama-server"
        log = (run / "server.log").read_text()
        assert "n_slots = 1, n_ctx_slot = 32768" in log
        for key, value in (("n_batch", "2048"), ("n_ubatch", "2048"),
                           ("flash_attn", "enabled"), ("kv_unified", "true")):
            assert re.search(rf"llama_context: {key}\s*= {value}\b", log)
        offers = re.findall(r"draft acceptance = .*?\(\s*(\d+) accepted /\s*(\d+) generated\)", log)
        assert len(offers) == (12 if mode == "mtp" else 0)
        rows = (run / "results.jsonl").read_text().splitlines()
        assert len(rows) == 12
        for i, line in enumerate(rows):
            r = json.loads(line)
            v, = r["values"]
            t = v["timings"]
            a, d = (map(int, offers[i]) if offers else (0, 0))
            assert 0 <= a <= d and (d > 0) == (mode == "mtp")
            assert (t.get("draft_n_accepted", 0), t.get("draft_n", 0)) == (a, d)
            assert t["cache_n"] == 0 and t["prompt_n"] == r["pp"] == (512,4096,16384)[i//4]
            assert t["predicted_n"] == v["n"] and r["rep"] == i % 4
            assert hashlib.sha256(v["sample"].encode()).hexdigest() == v["sha"]
            yield dict(engine=engine, mode=mode, trial=trial, rep=r["rep"],
                       prompt_tokens=r["pp"], context_tokens=32768, output_tokens=v["n"],
                       cache_tokens=t["cache_n"], drafted=d, accepted=a, output_sha256=v["sha"],
                       ttft_ms=1000*v["ttft"], decode_tps=1/v["tpot"],
                       prefill_tps=t["prompt_per_second"], guard_cpu_peak=guard["peak_other_cpu_cores"],
                       guard_gpu_peak=guard["peak_other_gpu_processes"])


def summary(rows):
    for engine, mode, size in itertools.product(("patched", "stock"), ("off", "mtp"), (512, 4096, 16384)):
        group = [r for r in rows if (r["engine"],r["mode"],r["prompt_tokens"]) == (engine,mode,size) and r["rep"]]
        assert {(r["trial"],r["rep"]) for r in group} == set(itertools.product(range(1,4),repeat=2))
        valid = [r for r in group if r["output_tokens"] == 128]
        off = {(r["trial"],r["rep"]):r["output_sha256"] for r in rows
               if (r["engine"],r["mode"],r["prompt_tokens"]) == (engine,"off",size)
               and r["rep"] and r["output_tokens"] == 128}
        matches = sum(off.get((r["trial"],r["rep"])) == r["output_sha256"] for r in valid)
        yield dict(engine=engine,mode=mode,prompt_tokens=size,context_tokens=32768,
                   decode_tps=round(statistics.median(r["decode_tps"] for r in valid),3) if valid else "",
                   valid_reps=len(valid),reps=len(group),drafted=sum(r["drafted"] for r in valid),
                   accepted=sum(r["accepted"] for r in valid),matches_off=matches if mode=="mtp" else "")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--raw",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    source = a.out / "requests.jsonl"
    if a.raw:
        source.write_text("".join(json.dumps(r)+"\n" for r in export(a.raw)))
    entries = list(summary([json.loads(line) for line in source.read_text().splitlines()]))
    with (a.out / "summary.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=entries[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(entries)
