"""Replay a fixed slot count against an HTTP server or native Strata process."""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from workload import CELLS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import client, strata, tokenizer

PREFILL = re.compile(r"prompt eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*tokens?")


def body(engine, model, row):
    data = dict(model=model, prompt=row["prompt"], stream=True)
    if engine == "ollama":
        data.update(raw=True, truncate=False, shift=False, keep_alive=-1,
                    options=dict(seed=1, temperature=0, num_predict=128, num_ctx=32768,
                                 num_batch=2048, draft_num_predict=0))
    else:
        data.update(seed=1, temperature=0, max_tokens=128, ignore_eos=False,
                    cache_prompt=False, stream_options={"include_usage": True})
    return json.dumps(data, ensure_ascii=False).encode()


def replay(a, tk, session):
    manifest = Path(__file__).with_name("workload.sha256")
    hashes = {name: h for h, name in (line.split() for line in manifest.read_text().splitlines())}
    for length, slots in CELLS:
        if slots != a.slots:
            continue
        for rep in range(4):
            cell = f"pp{length}-p{slots}-r{rep}"
            name = cell + ".jsonl"
            raw = (a.prompts / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != hashes[name]:
                raise ValueError(f"Trace mismatch in {name}")
            rows = [json.loads(line) for line in raw.splitlines()]
            out = a.out / cell
            out.mkdir()
            result = dict(engine=a.engine, slots=slots, cell=cell)
            if session:
                if not session.warmup(tk):
                    raise RuntimeError("Strata warmup failed")
                summary = session.run(rows, tk, out, rep)
            else:
                target = dict(api="ollama" if a.engine == "ollama" else "openai",
                              port=a.port, body_fn=lambda r: body(a.engine, a.model, r))
                start = a.log.stat().st_size if a.log else 0
                summary = client.execute(cell, {"trace": (rows, [length] * slots)},
                                         target, tk, out / "phase", rep)
                client.dump(out / "summary.json", summary)
                if a.log:
                    with a.log.open("rb") as f:
                        f.seek(start)
                        text = f.read().decode(errors="replace")
                    result["server_prefill"] = [
                        dict(tokens=int(n), ms=float(ms)) for ms, n in PREFILL.findall(text)
                    ]
            result.update(invalid_reason=summary.get("invalid_reason"))
            client.dump(out / "result.json", result)
            print(cell, summary["phases"]["trace"]["completed"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=["stock", "localai", "ollama", "strata"])
    parser.add_argument("tokenizer")
    parser.add_argument("prompts", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--slots", type=int, required=True, choices=[1, 4, 8])
    parser.add_argument("--model", default="m")
    parser.add_argument("--port", type=int)
    parser.add_argument("--log", type=Path)
    parser.add_argument("--native", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.engine == "strata" and not args.native:
        parser.error("Pass the Strata command after --native")
    if args.engine != "strata" and not args.port:
        parser.error("Pass the HTTP port with --port")
    args.out.mkdir(parents=True, exist_ok=True)
    tk = tokenizer.HfTokenizer(args.tokenizer)
    session = None
    if args.engine == "strata":
        session = strata.NativeSession(args.native, os.environ, args.out / "stderr.log",
                                       args.out / "events.log")
        session.scratch = args.out
    try:
        replay(args, tk, session)
    finally:
        if session:
            session.close()
