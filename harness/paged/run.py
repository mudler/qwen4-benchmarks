"""Replay the three HTTP configurations on one dedicated RTX 5090."""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request

from workload import CELLS, HERE, TOKENIZER, read_rows
from audit import ARMS, MODEL

HARNESS = HERE.parent
RTX = HARNESS / "extended/rtx5090"
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(RTX / "mmvq"))
from bench.client import execute
from bench.tokenizer import HfTokenizer
from guard import gpu_jobs, other_cpu


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n")


def digest(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def preflight(args):
    for line in (HERE / "traces.sha256").read_text().splitlines():
        sha, filename = line.split()
        if digest(args.workload / filename) != sha:
            raise ValueError(f"{filename} differs from the original workload")
    pins = {"v2.gguf": MODEL, "tokenizer.json": TOKENIZER}
    for path in ["native/bin/llama-server", "gen/grpc-server", "local-ai",
                 "build/bin/libllama.so", "native/bin/libllama.so",
                 "build/bin/libggml-cuda.so", "native/bin/libggml-cuda.so"]:
        pins[path] = args.pins[path]
    for name, sha in pins.items():
        if digest(name) != sha:
            raise ValueError(f"Hash mismatch in {name}")
    dump(args.out / "verified.json", pins)
    for binary, local in [("native/bin/llama-server", False), ("gen/grpc-server", True)]:
        check = subprocess.check_output(["ldd", binary], text=True, env=environment(local))
        if "not found" in check:
            raise RuntimeError(check)
    subprocess.run(["./local-ai", "--help"], check=True, stdout=subprocess.DEVNULL,
                   env=environment(True), timeout=30)


def environment(local):
    lib = Path.cwd() / ("build/bin" if local else "native/bin")
    deps = Path.cwd() / "deps/root/usr/lib/x86_64-linux-gnu"
    return dict(os.environ, LD_LIBRARY_PATH=f"{deps}:{lib}")


def microbatch(spec):
    # The 16-slot graph needs more GPU memory than the 5090 has at 2,048.
    return 256 if spec["slots"] >= 16 else 2048


def launch(arm, directory, spec, prefix, port):
    local = arm != "stock"
    env = environment(local)
    slots, pool = spec["slots"], spec["pool"]
    split = pool == 139264
    address = f"localhost:{port}"
    if not local:
        cmd = ["native/bin/llama-server", "-m", "v2.gguf", "--alias", "qwen4",
               "--host", "localhost", "--port", str(port), "--no-ui", "--jinja",
               "-ngl", "99", "-t", "14", "-np", str(slots), "-c", str(pool),
               "-fa", "on", "-b", "2048", "-ub", str(microbatch(spec)), "-kvu", "-ctk", "f16",
               "-ctv", "f16", "--fit", "off", "--repack", "-lm", "none", "-lzm", "off",
               "-ot", "per_layer_token_embd.weight=CPU", "-lv", "4", "-s", "1",
               "--cache-ram", "4096"]
        if split:
            cmd += ["-ncmoe", "5"]
    else:
        app = directory / "app"
        for name in ("home", "models", "data", "backends", "gen", "up", "config"):
            (app / name).mkdir(parents=True)
        env.update(HOME=str(app / "home"), TMPDIR=str(app))
        (app / "models/v2.gguf").symlink_to(Path("v2.gguf").resolve())
        config = (RTX / "qwen4.yaml").read_text()
        config = config.replace("context_size: 32768", f"context_size: {pool}")
        config = config.replace("parallel:1", f"parallel:{slots}")
        config = config.replace("ubatch:2048", f"ubatch:{microbatch(spec)}")
        if split:
            config += "  - n_cpu_moe:5\n"
        if prefix:
            config = config.replace("prompt_cache_all: false", "prompt_cache_all: true")
        if arm == "localai-on":
            config = config.replace("paged_kv:false", "paged_kv:true")
            config += "  - paged_preempt:true\n"
        (app / "models/qwen4.yaml").write_text(config + "  - verbosity:4\n")
        cmd = ["./local-ai", "run", "--address", address,
               "--models-path", str(app / "models"), "--data-path", str(app / "data"),
               "--backends-path", str(app / "backends"), "--generated-content-path", str(app / "gen"),
               "--upload-path", str(app / "up"), "--localai-config-dir", str(app / "config"),
               "--external-grpc-backends", f"llama-cpp:{Path('gen/grpc-server').resolve()}",
               "--disable-web-ui", "--log-level", "debug"]
    dump(directory / "command.json", cmd)
    with (directory / "server.log").open("wb") as file:
        return subprocess.Popen(cmd, stdout=file, stderr=subprocess.STDOUT,
                                env=env, start_new_session=True)


def body(row, prefix):
    return json.dumps(dict(model="qwen4", prompt=row["prompt"], max_tokens=row["max_tokens"],
                           seed=1, temperature=0, stream=True, ignore_eos=True, cache_prompt=prefix,
                           stream_options={"include_usage": True})).encode()


def gate(log, spec, arm):
    shape = re.search(r"n_slots = (\d+), n_ctx_slot = (\d+), kv_unified = 'true'", log)
    if not shape or int(shape[1]) != spec["slots"] or int(shape[2]) < spec["pool"]:
        raise RuntimeError("Unexpected KV layout")
    if arm != "stock" and f"paged serving: {arm.split('-')[1]}, prefill budget=0 " not in log:
        raise RuntimeError("Unverified paged mode")
    checks = {"slots": int(shape[1]), "allocated": int(shape[2]), "arm": arm}
    for name in ("n_batch", "n_ubatch"):
        values = re.findall(rf"\b{name}\s*=\s*(\d+)", log)
        expected = 2048 if name == "n_batch" else microbatch(spec)
        if not values or int(values[-1]) != expected:
            raise RuntimeError(f"Unverified {name}")
        checks[name] = int(values[-1])
    layers = re.search(r"offloaded (\d+)/(\d+) layers to GPU", log)
    if not layers or layers[1] != layers[2]:
        raise RuntimeError("Unexpected GPU layer count")
    checks["layers"] = int(layers[1])
    return checks


def ready(server, directory, port, arm, spec, prefix):
    url = f"http://localhost:{port}"
    for _ in range(240):
        if server.poll() is not None:
            raise RuntimeError(f"Server exited with {server.returncode}")
        try:
            with urllib.request.urlopen(url + ("/health" if arm == "stock" else "/readyz"), timeout=2):
                break
        except OSError:
            time.sleep(.5)
    else:
        raise RuntimeError("Startup timed out")
    request = urllib.request.Request(url + "/v1/completions",
                                     body({"prompt": "hello", "max_tokens": 2}, prefix),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as response:
        if b"[DONE]" not in response.read():
            raise RuntimeError("Initial completion failed")
    time.sleep(.25)
    log = (directory / "server.log").read_text(errors="replace")
    dump(directory / "startup.json", gate(log, spec, arm))


@contextmanager
def monitor(server):
    """Stop only this process group on overlap or low host memory."""
    stop = threading.Event()
    state = {"peak_other_cores": 0.0, "interrupted": ""}

    def watch():
        hz = os.sysconf("SC_CLK_TCK")
        prev, ticks, _ = other_cpu(os.getpid())
        while not stop.wait(.5):
            try:
                jobs = gpu_jobs()
                now, current, own = other_cpu(os.getpid())
                cpu = sum(current[k] - ticks[k] for k in current.keys() & ticks.keys())
                state["peak_other_cores"] = max(state["peak_other_cores"], cpu / hz / (now - prev))
                prev, ticks = now, current
                if any(Path(f"/proc/{pid}").exists() for pid in jobs - own):
                    raise RuntimeError("GPU overlap")
                mem = re.search(r"MemAvailable:\s*(\d+)", Path("/proc/meminfo").read_text())
                if int(mem[1]) < 1024 * 1024:
                    raise RuntimeError("Host memory under 1 GiB")
            except Exception as error:
                state["interrupted"] = str(error)
                if server.poll() is None:
                    os.killpg(server.pid, signal.SIGTERM)
                return

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        stop.set()
        thread.join()
        if server.poll() is None:
            os.killpg(server.pid, signal.SIGTERM)
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(server.pid, signal.SIGKILL)
            server.wait()


def measure(args, arm, cell, port, prefix, directory, state):
    spec = CELLS[cell]
    phases = {name: (read_rows(args.workload / spec[name]), args.counts[spec[name]])
              for name in ("trace", "incumbents", "prime", "probe") if name in spec}
    out = args.out / arm / cell
    target = dict(api="openai", host="localhost", port=port, body_fn=lambda row: body(row, prefix))
    log = directory / "server.log"
    offset = log.stat().st_size
    state["peak_other_cores"] = 0.0
    summary = execute(cell, phases, target, args.tokenizer, out / "phase", args.rep, spec=spec)
    peak = state["peak_other_cores"]
    time.sleep(.25)
    with log.open("rb") as file:
        file.seek(offset)
        part = file.read()
    timings = re.findall(rb"prompt eval time =\s*([0-9.]+) ms /\s*(\d+) tokens", part)
    prefill = [dict(ms=float(ms), tokens=int(n)) for ms, n in timings]
    dump(out / "summary.json", summary)
    status = "invalid" if summary["invalid_reason"] else "ok"
    if peak >= 1 or state["interrupted"]:
        status = "interference"
    result = dict(arm=arm, cell=cell, rep=args.rep, run="off", status=status,
                  slots=spec["slots"], pool_tokens=spec["pool"],
                  server_prefill=prefill, peak_other_cores=peak,
                  cpu_expert_layers=5 if spec["pool"] == 139264 else 0)
    dump(out / "result.json", result)
    print(time.strftime("%T"), arm, cell, status, summary["phases"]["trace"]["outcomes"], flush=True)


def groups(cells):
    result = defaultdict(list)
    for cell in cells:
        spec = CELLS[cell]
        fresh = cell if cell.startswith("prefix-") or "probe" in spec or "pressure" in cell else ""
        result[spec["slots"], spec["pool"], fresh].append(cell)
    return list(result.values())


def run(args):
    args.out.mkdir(parents=True, exist_ok=True)
    preflight(args)
    args.tokenizer = HfTokenizer("tokenizer.json")
    args.counts = json.loads((args.workload / "counts.json").read_text())
    for i, batch in enumerate(groups(args.cells)):
        offset = (args.rep + i) % len(ARMS)
        for arm in ARMS[offset:] + ARMS[:offset]:
            todo = [cell for cell in batch if not (args.out / arm / cell / "result.json").exists()]
            if not todo:
                continue
            if gpu_jobs():
                sys.exit("GPU busy")
            with socket.socket() as sock:
                sock.bind(("localhost", 0))
                port = sock.getsockname()[1]
            first = todo[0]
            print(time.strftime("%T"), "starting", arm, todo, flush=True)
            folder = args.out / "servers" / arm / f"{first}-{time.time_ns()}"
            folder.mkdir(parents=True)
            prefix = first.startswith("prefix-")
            server = launch(arm, folder, CELLS[first], prefix, port)
            with monitor(server) as state:
                ready(server, folder, port, arm, CELLS[first], prefix)
                for cell in todo:
                    measure(args, arm, cell, port, prefix, folder, state)
                    if state["interrupted"]:
                        sys.exit(state["interrupted"])
                    if server.poll() is not None:
                        sys.exit("Server exited")
            time.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", type=Path)
    parser.add_argument("out", type=lambda p: Path(p).resolve())
    parser.add_argument("pins", type=lambda p: json.loads(Path(p).read_text()))
    parser.add_argument("--rep", type=int, default=0)
    parser.add_argument("--cells", nargs="+", choices=list(CELLS),
                        default=sorted(CELLS, key=lambda x: (not x.startswith("short-"), CELLS[x]["slots"], x)))
    run(parser.parse_args())
