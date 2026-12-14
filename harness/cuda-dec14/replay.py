"""Send one launch's workload to an already running local server."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
from pathlib import Path
from statistics import median
import threading
import time
from urllib.request import Request, urlopen

MANIFEST = Path(__file__).resolve().parents[1] / "extended" / "workload.sha256"


def post(route, **body):
    request = Request(f"http://127.0.0.1:{args.port}/{route}",
                      data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
    return urlopen(request, timeout=900)


def prompts(length, rep):
    path = Path(f"pp{length}-p{args.streams}-r{rep}.jsonl")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != digests[path.name]:
        raise ValueError(f"prompt checksum differs for {path}")
    values = [json.loads(row)["prompt"] for row in content.splitlines()]
    if len(values) != args.streams:
        raise ValueError(f"wrong stream count for {path}")
    return values


def stream(prompt, barrier):
    barrier.wait()
    start = time.monotonic()
    stamps, pieces = [], []
    usage, timing = {}, {}
    with post("v1/completions", model="qwen4", prompt=prompt, stream=True,
              seed=1, temperature=0, max_tokens=128, ignore_eos=False,
              cache_prompt=False, stream_options={"include_usage": True}) as response:
        for line in response:
            if not line.startswith(b"data:"):
                continue
            if line[5:].strip() == b"[DONE]":
                break
            event = json.loads(line[5:])
            usage = event.get("usage") or usage
            timing = event.get("timings") or timing
            for choice in event.get("choices", []):
                if choice.get("text"):
                    stamps.append(time.monotonic())
                    pieces.append(choice["text"])
    end = time.monotonic()
    count = usage.get("completion_tokens") or timing.get("predicted_n")
    if (count and count != 128) or len(stamps) < 2:
        raise ValueError(f"check server output counts before timing: {count}")
    return dict(count=count, start=start, first=stamps[0], last=stamps[-1], end=end,
                sha=hashlib.sha256("".join(pieces).encode()).hexdigest())


def http():
    if args.test == "rows":
        for rep, temp in [(1, 0), (2, 0.6)]:
            with post("completion", prompt=prompts(512, rep), n_predict=24 if temp else 128,
                      cache_prompt=False, seed=1, temperature=temp, ignore_eos=False,
                      return_tokens=True, stream=False) as response:
                batch = sorted(json.load(response), key=lambda row: row["index"])
            print(json.dumps({"ordered": [row["tokens"] for row in batch]}))
    lengths = {"ssm": [4096, 16384], "api-ssm": [512, 4096, 16384],
               "long": [16384]}.get(args.test, [512])
    rounds = {"ssm": 3, "long": 2, "cold": 1}.get(args.test, 4)
    for length in lengths:
        for rep in range(rounds):
            offset = args.log.stat().st_size if args.log else None
            barrier = threading.Barrier(args.streams)
            with ThreadPoolExecutor(args.streams) as pool:
                rows = list(pool.map(lambda p: stream(p, barrier), prompts(length, rep)))
            time.sleep(0.1)
            if args.log:
                with args.log.open("rb") as f:
                    f.seek(offset)
                    log = f.read()
                counts = re.findall(rb"\beval time =\s*[\d.]+ ms /\s*(\d+) tokens", log)
                if sorted(map(int, counts)) != [128]*len(rows) + [length]*len(rows):
                    raise ValueError(f"server count mismatch: {counts}")
                prompt_ms = re.findall(rb"prompt eval time =\s*([\d.]+) ms", log)
                if len(rows) == 1 and len(prompt_ms) == 1:
                    rows[0]["prefill"] = length * 1000 / float(prompt_ms[0])
            elif any(r["count"] != 128 for r in rows):
                raise ValueError("use --log when usage counts are absent")
            wall = max(r["end"] for r in rows) - min(r["start"] for r in rows)
            span = max(r["last"] for r in rows) - min(r["first"] for r in rows)
            print(json.dumps(dict(prompt=length, rep=rep, burst=128*len(rows)/wall,
                                  decode_window=127*len(rows)/span,
                                  stream=median(127/(r["last"]-r["first"]) for r in rows),
                                  ttft_ms=1000*median(r["first"]-r["start"] for r in rows),
                                  rows=rows)), flush=True)


def tokenize(text):
    with post("tokenize", content=text, add_special=False) as response:
        return json.load(response)["tokens"]


def a100():
    code = tokenize("def merge(values, offset):\n    return sorted(value + offset for value in values)\n")
    prose = tokenize("The Alpine valley gathers meltwater throughout the spring. Snowmelt reaches the river before the orchards need irrigation. Record the flow at the bridge every morning and compare the readings with the last year. ")
    tail = tokenize("\n# Write a complete implementation with property tests, including edge cases.\ndef ")

    def send(size, count, idx, streams=1, temp=0.0, ordered=False):
        def prompt(j):
            prefix = tokenize(f"# Sample {j*3+idx} specifications\n")
            body = prose if size == 16384 else code
            return prefix + (body * 1600)[:size-len(prefix)-len(tail)] + tail

        def generate(tokens):
            with post("completion", prompt=tokens, n_predict=count, seed=1,
                      cache_prompt=False, return_tokens=True, temperature=temp,
                      repeat_penalty=1.0, top_k=40, top_p=0.95, min_p=0.05, ignore_eos=False,
                      samplers=["top_k", "top_p", "min_p", "temperature"]) as response:
                return json.load(response)

        barrier = threading.Barrier(streams)

        def one(j):
            tokens = prompt(j)
            barrier.wait()
            start = time.monotonic()
            row = generate(tokens)
            end = time.monotonic()
            return dict(start=start, end=end, tokens=row["tokens"], timings=row["timings"])

        if ordered:
            rows = generate([prompt(j) for j in range(streams)])
            print(json.dumps({"ordered": [r["tokens"] for r in rows]}))
        else:
            with ThreadPoolExecutor(streams) as pool:
                rows = list(pool.map(one, range(streams)))
            print(json.dumps(dict(prompt=size, idx=idx, temperature=temp, count=count,
                                  rows=rows)), flush=True)

    send(2048, 8, -1)
    long = args.test == "a100-long"
    for idx in range(4 if long else 2):
        for size in ([4096, 16384] if long else [2048, 4096]):
            send(size, 128, idx)
    if long:
        send(4096, 128, 4, temp=0.65)
        return
    send(2048, 64, 2, temp=0.65)
    for p in (4, 8):
        send(128, 16, -1, p)
        for idx in range(3):
            send(128, 96, idx, p)
    if args.ordered:
        for p in (4, 8):
            for idx in range(3):
                send(128, 96, idx, p, ordered=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", choices=["rows", "ssm", "api-ssm", "api", "cold", "long",
                                         "a100", "a100-long"])
    parser.add_argument("--port", type=int, default=18221)
    parser.add_argument("--streams", type=int, choices=[1, 4, 8], default=1)
    parser.add_argument("--ordered", action="store_true")
    parser.add_argument("--log", type=Path, help="server timing log for count checks")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args()
    if args.test.startswith("a100"):
        a100()
    else:
        digests = {name: digest for digest, name in
                   (line.split() for line in args.manifest.read_text().splitlines())}
        http()
