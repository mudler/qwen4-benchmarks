"""One real API process, with backend timing counters read from its stderr."""

import hashlib
import json
import os
import signal
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from launch import prepare

name, arm, weights, count, part = sys.argv[1:]
assert arm in ["release", "master"] and weights in ["apex", "q8"]
slots = int(count)
folder = Path("runs") / name
folder.mkdir()
model = "v2.gguf" if weights == "apex" else "Q8_0/Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf"
assert Path(model).is_file()
port = 19398
url = f"http://localhost:{port}"
lengths = [512, 4096, 16384] if slots == 1 and part == "all" else [512]
if part == "medium":
    lengths = [512, 4096]
if part == "long":
    lengths = [16384]
manifest = {s.split()[1]: s.split()[0] for s in Path("workload.sha256").read_text().splitlines()}


def prompts(length, rep):
    file = Path(f"pp{length}-p{slots}-r{rep}.jsonl")
    if hashlib.sha256(file.read_bytes()).hexdigest() != manifest[file.name]:
        raise ValueError(file)
    rows = list(map(json.loads, file.read_text().splitlines()))
    if len(rows) != slots:
        raise ValueError(file)
    return rows


def snapshot():
    t = time.monotonic()
    fields = {"t": t}
    for path in [Path("/proc/meminfo")]:
        for l in path.read_text().splitlines():
            if l.split(":")[0] in ("MemAvailable", "SwapFree", "SwapTotal"):
                fields[l.split(":")[0]] = int(l.split()[1])
    for p in Path("/proc").glob("[0-9]*/exe"):
        try:
            if str(p.readlink()).startswith(str(Path(arm).resolve()) + "/gen/grpc-server"):
                for src in ("io", "status"):
                    for l in (p.parent / src).read_text().splitlines():
                        if l.split(":")[0] in ("read_bytes", "VmRSS", "VmSwap", "VmHWM"):
                            fields[l.split(":")[0]] = int(l.split()[1])
        except OSError:
            pass
    return fields


def request(row, barrier):
    body = {
        "model": "qwen4",
        "prompt": row["prompt"],
        "stream": True,
        "seed": 1,
        "temperature": 0,
        "max_tokens": 128,
        "cache_prompt": False,
        "ignore_eos": False,
        "stream_options": {"include_usage": True},
    }
    req = urllib.request.Request(
        url + "/v1/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    pieces, stamps = [], []
    usage, reason = {}, None
    barrier.wait(timeout=45)
    start = time.monotonic()
    with urllib.request.urlopen(req, timeout=290) as stream:
        for l in stream:
            stamp = time.monotonic()
            if not l.startswith(b"data:") or l[5:].strip() == b"[DONE]":
                continue
            event = json.loads(l[5:])
            if event.get("error"):
                raise RuntimeError(event["error"])
            usage = event.get("usage") or usage
            choices = event.get("choices") or []
            if not choices:
                continue
            reason = choices[0].get("finish_reason") or reason
            text = choices[0].get("text")
            if text:
                stamps.append(stamp)
                pieces.append(text)
    if not stamps:
        raise ValueError("no text")
    return {
        "start": start,
        "first": stamps[0],
        "last": stamps[-1],
        "end": time.monotonic(),
        "usage": usage,
        "reason": reason,
        "sha": hashlib.sha256("".join(pieces).encode()).hexdigest(),
        "stamps": stamps,
        "pieces": pieces,
    }


cmd, env = prepare(arm, model, slots, port, folder)
(folder / "config.json").write_text(
    json.dumps({"command": cmd, "weights": weights, "arm": arm, "slots": slots, "lengths": lengths})
)
log = folder / "server.log"
with log.open("wb") as fh, (folder / "results.jsonl").open("w") as records:
    proc = subprocess.Popen(cmd, stdout=fh, stderr=fh, env={**os.environ, **env})

    def monitor():
        with (folder / "mem.jsonl").open("w") as out:
            while proc.poll() is None:
                print(json.dumps(snapshot()), file=out, flush=True)
                time.sleep(0.5)

    threading.Thread(target=monitor, daemon=True).start()
    try:
        for _ in range(120):
            if proc.poll() is not None:
                raise RuntimeError("API process exited")
            try:
                with urllib.request.urlopen(url + "/readyz", timeout=2) as res:
                    if res.status == 200:
                        break
            except OSError:
                time.sleep(0.5)
        else:
            raise TimeoutError("not ready")
        with ThreadPoolExecutor(slots) as pool:
            for n in lengths:
                for rep in range(4):
                    barrier = threading.Barrier(slots)
                    offset = log.stat().st_size
                    before = snapshot()
                    values = list(
                        pool.map(lambda row, sync=barrier: request(row, sync), prompts(n, rep))
                    )
                    after = snapshot()
                    time.sleep(0.2)
                    stop = log.stat().st_size
                    row = {
                        "pp": n,
                        "rep": rep,
                        "start": offset,
                        "stop": stop,
                        "before": before,
                        "after": after,
                        "values": values,
                    }
                    print(json.dumps(row), file=records, flush=True)
                    print(
                        name,
                        n,
                        rep,
                        round(statistics.median(v["first"] - v["start"] for v in values), 3),
                        flush=True,
                    )
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=25)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
