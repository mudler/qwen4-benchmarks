"""One resident process and one slot count. Store raw responses and log boundaries locally."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import urllib.request

name, engine, weights, mode, count, part = sys.argv[1:]
slots = int(count)
device = os.getenv("DEVICE", "rtx5090")
port = int(os.getenv("PORT", "19398"))
url = f"http://127.0.0.1:{port}"
folder = Path("runs") / name
folder.mkdir()
model = "v2.gguf" if weights == "apex" else "Q8_0/Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf"
if not Path(model).is_file():
    raise FileNotFoundError(model)
if engine not in ("stock", "localai", "ollama") or mode not in ("mtp", "off", "auto"):
    raise ValueError(name)
enabled = mode != "off"
lengths = ([512, 4096, 16384] if slots == 1 else [512]) if part == "all" else [int(part)]
manifest = {s.split()[1]: s.split()[0] for s in Path("workload.sha256").read_text().splitlines()}


def prompts(length, rep):
    file = Path(f"pp{length}-p{slots}-r{rep}.jsonl")
    if hashlib.sha256(file.read_bytes()).hexdigest() != manifest[file.name]:
        raise ValueError(file)
    rows = list(map(json.loads, file.read_text().splitlines()))
    if len(rows) != slots:
        raise ValueError(file)
    return rows


def command():
    if engine == "stock":
        cmd = ["native/bin/llama-server", "-m", model, "-ngl", "99", "-np", count, "-c", "32768",
               "-fa", "on", "-b", "2048", "-ub", "2048", "-kvu", "-ctk", "f16", "-ctv", "f16",
               "--fit", "off", "--no-repack", "--no-ui", "--port", str(port), "-lv", "4"]
        if device == "rtx5090":
            cmd += ["-ot", "per_layer_token_embd.weight=CPU", "-lm", "none",
                    "-lzm", "off" if weights == "apex" else "auto"]
            if weights == "q8":
                from launch import cpu_moe
                cmd += ["-ncmoe", str(cpu_moe())]
        if enabled:
            cmd += ["--spec-type", "draft-mtp", "--spec-draft-n-max", "3"]
        return cmd, {}
    from launch import prepare
    return prepare(engine, device, model, weights, mode, slots, port, folder)


def request(row, barrier):
    if engine == "ollama":
        endpoint = "/api/generate"
        body = dict(model="qwen4-"+weights, prompt=row["prompt"], stream=True,
                    raw=True, truncate=False, shift=False, keep_alive=-1,
                    options=dict(seed=1, temperature=0, num_predict=128, num_ctx=32768,
                                 num_batch=2048, draft_num_predict=3 if enabled else 0))
    else:
        endpoint = "/v1/completions"
        body = dict(model="qwen4", prompt=row["prompt"], stream=True, seed=1, temperature=0,
                    max_tokens=128, cache_prompt=False, ignore_eos=False,
                    stream_options={"include_usage": True})
    req = urllib.request.Request(url + endpoint, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    pieces, stamps = [], []
    timings, usage, final = {}, {}, {}
    barrier.wait(timeout=60)
    start = time.monotonic()
    with urllib.request.urlopen(req, timeout=900) as stream:
        for line in stream:
            stamp = time.monotonic()
            if engine == "ollama":
                event = json.loads(line)
                piece = event.get("response")
                if event.get("done"):
                    final = {k: v for k, v in event.items() if k != "context"}
            else:
                if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
                    continue
                event = json.loads(line[5:])
                choices = event.get("choices")
                piece = choices[0].get("text") if choices else None
                if choices and choices[0].get("finish_reason"):
                    final["reason"] = choices[0]["finish_reason"]
            if event.get("error"):
                raise RuntimeError(event["error"])
            timings = event.get("timings") or timings
            usage = event.get("usage") or usage
            if piece:
                stamps.append(stamp)
                pieces.append(piece)
    return dict(start=start, end=time.monotonic(), stamps=stamps, pieces=pieces,
                timings=timings, usage=usage, final=final)


for n in lengths:
    for r in range(4):
        prompts(n, r)
cmd, env = command()
(folder / "config.json").write_text(json.dumps(dict(command=cmd, device=device, engine=engine,
    weights=weights, mode=mode, slots=slots, lengths=lengths, max_draft=3 if enabled else 0)))
log = folder / "server.log"
with log.open("wb") as handle, (folder / "results.jsonl").open("w") as records:
    proc = subprocess.Popen(cmd, stdout=handle, stderr=handle, env={**os.environ, **env})
    try:
        health = {"stock": "/health", "localai": "/readyz", "ollama": "/api/version"}[engine]
        for _ in range(600):
            if proc.poll() is not None:
                raise RuntimeError(f"server exited {proc.returncode}")
            try:
                with urllib.request.urlopen(url + health, timeout=2) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise TimeoutError(health)
        if engine == "ollama":
            from launch import preload
            preload(url, env, weights, model, enabled, folder)
        with ThreadPoolExecutor(slots) as pool:
            for n in lengths:
                for rep in range(4):
                    barrier = threading.Barrier(slots)
                    offset = log.stat().st_size
                    values = list(pool.map(lambda row: request(row, barrier), prompts(n, rep)))
                    time.sleep(0.1)
                    result = dict(pp=n, rep=rep, start=offset, stop=log.stat().st_size, values=values)
                    print(json.dumps(result), file=records, flush=True)
                    print(name, n, rep, [(len(v["pieces"]),v["timings"].get("draft_n")) for v in values], flush=True)
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=90)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
