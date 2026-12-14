"""Reconcile per-request SSE metrics with batch boundaries and prompt timings."""
import csv
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys


def trace_rows(path, export):
    _, trial, batch = path.name.split("-")
    trial, batch = int(trial), int(batch)
    guard = json.loads(Path(path.name + "-guard.json").read_text())
    assert guard["exit_status"] == guard["peak_other_gpu_processes"] == 0
    assert guard["peak_other_cpu_cores"] < 1
    args = json.loads((path / "config.json").read_text())
    assert args["env"] == {} and args["options"]["arm"] == "patched"
    command = args["command"]
    assert all(int(command[command.index(flag)+1]) == batch for flag in ("-ub", "-b"))
    log = (path / "server.log").read_text()
    assert "n_slots = 1, n_ctx_slot = 32768, kv_unified = 'true'" in log
    assert all(int(re.search(rf"llama_context: {flag}\s+= (\d+)", log)[1]) == batch
               for flag in ("n_batch", "n_ubatch"))
    def mib(name):
        return float(re.search(name + r" buffer size =\s+([0-9.]+) MiB", log)[1])
    gpu = (path / "gpu.csv").read_text().splitlines()[1:]
    peak = max(int(line.split(",")[1]) for line in gpu if line.strip())
    tasks = re.findall(r"task (\d+) \| new prompt, .*task.n_tokens = 16384", log)
    records = [json.loads(line) for line in (path / "results.jsonl").read_text().splitlines()]
    result = subprocess.check_output([sys.executable, export, path], text=True)
    rows = [json.loads(line) for line in result.splitlines()]
    assert len(records) == len(tasks) == len(rows) == 4
    for i, (row, record, task) in enumerate(zip(rows, records, tasks)):
        assert row["rep"] == record["rep"] == i and row["cached_tokens"] == 0
        assert row["input_tokens"] == row["prompt_tokens"] == 16384
        v, = record["values"]
        assert hashlib.sha256(v["sample"].encode()).hexdigest() == row["output_sha256"]
        assert v["timings"]["prompt_n"] == 16384 and v["usage"]["prompt_tokens"] == 16384
        ms = v["timings"]["prompt_ms"]
        assert abs(16384000 / ms - row["prefill_tps"]) < 1e-5
        prefix = rf"task {task} \| "
        printed = re.search(prefix + r"prompt eval time =\s+([0-9.]+) ms /\s+16384 tokens", log)
        assert abs(float(printed[1]) - ms) <= 0.006
        offsets = list(map(int, re.findall(prefix + r"cached n_tokens = (\d+)", log)))
        assert offsets[0] == 0
        chunks = [b-a for a,b in zip(offsets, offsets[1:]+[16384])]
        assert all(0 < n <= batch for n in chunks)
        checkpoints = list(map(int, re.findall(prefix + r"created context checkpoint .*?n_tokens = (\d+)", log)))
        row.update(weights="NVFP4-GGUF", trial=trial, batch=batch, ubatch=batch, chunks=chunks,
                   checkpoints=checkpoints, prompt_ms=ms, gpu_model_mib=mib("CUDA0 model"),
                   host_model_mib=mib("CPU model"), gpu_compute_mib=mib("CUDA0 compute"),
                   peak_gpu_mib=peak, other_cpu_peak=guard["peak_other_cpu_cores"],
                   other_gpu_peak=guard["peak_other_gpu_processes"])
        yield row


def summarize(rows, output):
    index = {(r["batch"], r["trial"], r["rep"]): r for r in rows}
    assert len(index) == len(rows)
    assert all(r["status"] == "ok" and r["output_tokens"] == 128 for r in rows)
    batches = sorted({r["batch"] for r in rows})
    assert batches[0] == 2048 and len(rows) == len(batches) * 12
    summary = []
    for batch in batches:
        ratios, records, same = [], [], 0
        for trial in (1, 2, 3):
            values = []
            for rep in (1, 2, 3):
                base = index[2048, trial, rep]
                row = index[batch, trial, rep]
                same += row["output_sha256"] == base["output_sha256"]
                values.append(base["prompt_ms"] / row["prompt_ms"])
                records.append(row)
            ratios.append(median(values))
        summary.append(dict(batch=batch, samples=len(records), equal_to_2048=same,
                            prompt_ms=median(r["prompt_ms"] for r in records),
                            prefill_tps=median(r["prefill_tps"] for r in records),
                            ttft_ms=median(r["ttft_ms"] for r in records),
                            decode_tps=median(r["decode_tps"] for r in records),
                            peak_gpu_mib=max(r["peak_gpu_mib"] for r in records),
                            paired_speedup=median(ratios), trial1=ratios[0], trial2=ratios[1], trial3=ratios[2]))
    with output.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=summary[0].keys(), lineterminator="\n")
        writer.writeheader()
        for row in summary:
            writer.writerow({k: round(v, 4) if isinstance(v, float) else v for k,v in row.items()})


if __name__ == "__main__":
    out = Path("results")
    out.mkdir(exist_ok=True)
    data = out / "timings.jsonl"
    if sys.argv[1:] == ["--summary"]:
        rows = [json.loads(line) for line in data.read_text().splitlines()]
    else:
        rows = [row for path in sorted(Path("runs").glob("chunk-*")) for row in trace_rows(path, sys.argv[1])]
        data.write_text("".join(json.dumps(row) + "\n" for row in rows))
    summarize(rows, out / "summary.csv")
