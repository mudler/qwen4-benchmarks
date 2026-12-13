"""Measure server prefill, first-token latency, and generation on the shared Qwen4 workload."""

import argparse
import concurrent.futures
import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from statistics import median


def parse():
    p = argparse.ArgumentParser()
    p.add_argument(
        "arm",
        choices=[
            "stock",
            "localai",
            "pdl-off",
            "patched",
            "stream",
            "hc",
            "index",
            "streamoff",
            "devcache",
            "ram",
            "stockram",
        ],
    )
    p.add_argument("--name")
    p.add_argument("--model", default="v2.gguf")
    p.add_argument("--repack", action="store_true")
    p.add_argument("--slots", type=int, default=1)
    p.add_argument("--lengths", type=int, nargs="+", default=[512, 4096, 16384])
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--ctx", type=int, default=32768)
    p.add_argument("--port", type=int, default=18221)
    p.add_argument("--device", type=int, default=16384)
    p.add_argument("--host", type=int, default=4096)
    p.add_argument("--cpu", type=int, default=8)
    p.add_argument("--trace", action="store_true")
    p.add_argument(
        "--switch",
        action="append",
        default=[],
        choices=[
            "MMQ_STREAM_K_ORDER",
            "SMALL_K_INCLUSIVE",
            "SPLIT_GATE",
            "MMVQ_GEOM",
            "MOE_GROUP_SMALL",
            "HC_NORM",
            "LI_SMALL_TILE",
        ],
    )
    p.add_argument("--pilot", choices=["auto", "none"])
    return p.parse_args()


args = parse()
name = args.name or args.arm + "-p" + str(args.slots)
out = Path("runs") / name
out.mkdir(parents=True, exist_ok=False)
lock = os.open("bench.lock", os.O_CREAT | os.O_WRONLY, 0o600)
fcntl.flock(lock, fcntl.LOCK_EX)


def gpu():
    return (
        subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"],
            text=True,
        )
        .strip()
        .splitlines()
    )


if gpu():
    raise RuntimeError("GPU busy")
url = "http://localhost:" + str(args.port)
exe = "native" if args.arm in ["stock", "stockram"] else "build"
cmd = [
    exe + "/bin/llama-server",
    "-m",
    args.model,
    "-ngl",
    "99",
    "-np",
    str(args.slots),
    "-c",
    str(args.ctx),
    "-fa",
    "on",
    "-b",
    "2048",
    "-ub",
    "2048",
    "-kvu",
    "-ctk",
    "f16",
    "-ctv",
    "f16",
    "--fit",
    "off",
    "--repack" if args.repack else "--no-repack",
    "-ot",
    "per_layer_token_embd.weight=CPU",
    "--no-ui",
    "--port",
    str(args.port),
]
env = {}
if args.pilot == "none":
    cmd += ["-lm", "none", "-lv", "4"]
elif not args.pilot:
    if args.model == "v2.gguf" and args.arm != "devcache":
        cmd += ["-lm", "none", "-lzm", "off"]
    elif args.model != "v2.gguf":
        cmd += ["-lm", "none", "-lzm", "auto"]
    cmd += ["-lv", "4"]
if args.arm in ["stream", "streamoff", "devcache"]:
    cmd += ["--moe-cache-mib", str(args.device)]
    if args.arm != "devcache":
        cmd += ["--moe-cache-host-mib", str(args.host)]
    if args.arm == "streamoff":
        env["LLAMA_LOCALAI_MOE_STREAM"] = "0"
if args.arm in ["ram", "stockram"]:
    cmd += ["-ncmoe", str(args.cpu)]
if args.arm == "hc":
    env["LLAMA_LOCALAI_HC_NORM"] = "1"
if args.arm == "index":
    env["LLAMA_LOCALAI_LI_SMALL_TILE"] = "1"
if args.arm == "localai":
    cmd = ["bash", "frontend.sh", str(args.port), args.model]
if args.arm == "pdl-off":
    env["LLAMA_LOCALAI_PDL_STAGE"] = "0"
for switch in args.switch:
    env["LLAMA_LOCALAI_" + switch] = "1"
if args.trace:
    env.update(LD_PRELOAD="./trace.so", LLAMA_LOCALAI_MOE_STREAM_LOG="1")
(out / "config.json").write_text(
    json.dumps({"command": cmd, "env": env, "options": vars(args)}, indent=2)
)


def stats(file, keys):
    lines = Path(file).read_text().splitlines()
    return {
        k: int(v.split()[0])
        for k, v in (line.split(":", 1) for line in lines if ":" in line)
        if k in keys
    }


def snapshot():
    pid = server.pid
    if args.arm == "localai" and args.model != "v2.gguf":
        for task in Path(f"/proc/{server.pid}/task").glob("*/children"):
            try:
                for child in task.read_text().split():
                    if Path(f"/proc/{child}/comm").read_text().strip() == "grpc-server":
                        pid = int(child)
                        break
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
            if pid != server.pid:
                break
    return dict(
        pid=pid,
        t=time.time(),
        **stats("/proc/meminfo", ["MemAvailable", "SwapFree", "Cached"]),
        **stats(
            f"/proc/{pid}/status",
            ["VmRSS", "RssAnon", "RssFile", "VmLck", "VmPin", "VmSwap"],
        ),
        **stats(f"/proc/{pid}/io", ["read_bytes", "rchar"]),
    )


def monitor():
    with (out / "mem.jsonl").open("w") as f:
        while server.poll() is None:
            try:
                s = snapshot()
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                break
            print(json.dumps(s), file=f, flush=True)
            if s["MemAvailable"] < 750 * 1024:
                server.send_signal(signal.SIGINT)
                return
            time.sleep(0.25)


def generate(row, barrier):
    body = {
        "model": "qwen4",
        "prompt": row["prompt"],
        "stream": True,
        "seed": 1,
        "temperature": 0,
        "max_tokens": 128,
        "ignore_eos": False,
        "cache_prompt": False,
        "stream_options": {"include_usage": True},
    }
    req = urllib.request.Request(
        url + "/v1/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    times = []
    chunks = []
    timings = {}
    usage = {}
    barrier.wait()
    log_offset = (out / "server.log").stat().st_size
    start = time.monotonic()
    with urllib.request.urlopen(req, timeout=600) as resp:
        for line in resp:
            t = time.monotonic()
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            x = json.loads(data)
            if "error" in x:
                raise RuntimeError(x["error"])
            if x.get("timings"):
                timings = x["timings"]
            if x.get("usage"):
                usage = x["usage"]
            if x.get("choices") and x["choices"][0].get("text"):
                times.append(t)
                chunks.append(x["choices"][0]["text"])
    end = time.monotonic()
    n = usage.get("completion_tokens", timings.get("predicted_n", 0))
    if args.arm == "localai":
        # The frontend does not always return usage in the final SSE chunk.
        # This single-slot run obtains the engine counts from the gRPC log.
        assert args.slots == 1
        with (out / "server.log").open("rb") as f:
            f.seek(log_offset)
            log = b""
            for _ in range(50):
                log += f.read()
                prompt = re.search(
                    rb"prompt eval time =\s*([0-9.]+) ms /\s*(\d+) tokens", log
                )
                gen = re.search(
                    rb"\|\s*eval time =\s*([0-9.]+) ms /\s*(\d+) tokens", log
                )
                if prompt and gen:
                    break
                time.sleep(0.01)
            else:
                raise RuntimeError("No matching prompt and generation timing record")
        n = int(gen[2])
        timings["prompt_n"] = int(prompt[2])
        timings["prompt_per_second"] = int(prompt[2]) * 1000 / float(prompt[1])
        usage.update(prompt_tokens=int(prompt[2]), completion_tokens=n)
    assert n > 1 and len(times) > 1, (n, len(times))
    return {
        "start": start,
        "end": end,
        "ttft": times[0] - start,
        "tpot": (times[-1] - times[0]) / (n - 1),
        "n": n,
        "usage": usage,
        "timings": timings,
        "sha": hashlib.sha256("".join(chunks).encode()).hexdigest(),
        "sample": "".join(chunks),
        "chunks": len(times),
        "first": times[0],
        "last": times[-1],
    }


def run():
    for _ in range(1200):
        if server.poll() is not None:
            raise RuntimeError("server exited")
        try:
            with urllib.request.urlopen(
                url + ("/readyz" if args.arm == "localai" else "/health"), timeout=1
            ) as r:
                if r.status == 200:
                    break
        except OSError:
            pass
        time.sleep(0.5)
    else:
        raise RuntimeError("startup timeout")
    print(name, "ready", time.monotonic() - launch, flush=True)
    with (
        (out / "results.jsonl").open("w") as f,
        concurrent.futures.ThreadPoolExecutor(args.slots) as pool,
    ):
        for pp in args.lengths:
            for rep in range(args.rounds + 1):
                file = Path(
                    f"pp{pp}-p{args.slots}-r{(rep - 1) % 3 + 1 if rep else 0}.jsonl"
                )
                rows = [json.loads(line) for line in file.read_text().splitlines()]
                assert len(rows) == args.slots
                before = snapshot()
                barrier = threading.Barrier(args.slots)
                values = list(
                    pool.map(lambda row, barrier=barrier: generate(row, barrier), rows)
                )
                after = snapshot()
                result = {
                    "name": name,
                    "pp": pp,
                    "slots": args.slots,
                    "rep": rep,
                    "warmup": rep == 0,
                    "values": values,
                    "before": before,
                    "after": after,
                    "total": sum(v["n"] for v in values)
                    / (max(v["end"] for v in values) - min(v["start"] for v in values)),
                    "read": after["read_bytes"] - before["read_bytes"],
                }
                print(json.dumps(result), file=f, flush=True)
                print(
                    name,
                    pp,
                    rep,
                    round(median(v["ttft"] for v in values), 3),
                    round(median(1 / v["tpot"] for v in values), 2),
                    round(result["total"], 2),
                    round(result["read"] / 2**20),
                    values[0]["timings"],
                    flush=True,
                )


with (out / "gpu.csv").open("w") as log, (out / "server.log").open("w") as srv:
    watcher = subprocess.Popen(
        [
            "nvidia-smi",
            "--query-gpu=timestamp,memory.used,utilization.gpu,clocks.sm,clocks.mem,temperature.gpu,power.draw",
            "--format=csv,nounits",
            "-lms",
            "250",
        ],
        stdout=log,
    )
    launch = time.monotonic()
    server = subprocess.Popen(cmd, stdout=srv, stderr=srv, env={**os.environ, **env})
    threading.Thread(target=monitor, daemon=True).start()
    try:
        run()
    finally:
        if server.poll() is None:
            server.send_signal(signal.SIGINT)
            server.wait(timeout=120)
        watcher.terminate()
        watcher.wait()
        if gpu():
            print("GPU still busy", flush=True)
