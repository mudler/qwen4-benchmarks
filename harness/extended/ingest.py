"""Export only numeric measurements and public labels from replay directories."""
import argparse
import json
import re
from pathlib import Path

INTERFACES = {"stock": "completions", "localai": "completions",
              "ollama": "generate", "strata": "native"}


def read(path):
    return json.loads(path.read_text()) if path.exists() else {}


def extract(result, record, n, p):
    usage = record.get("usage") or {}
    native = record.get("native") or {}
    timing = record.get("timings") or {}
    details = usage.get("prompt_tokens_details") or {}
    counters = [timing.get("cache_n"), details.get("cached_tokens"),
                native.get("prompt_eval_cached_count")]
    cache = max((x for x in counters if x is not None), default=None)
    count = (timing.get("prompt_n") or native.get("prompt_eval_count")
             or native.get("n_prompt") or usage.get("prompt_tokens") or None)
    generated = (usage.get("completion_tokens") or native.get("eval_count")
                 or native.get("n_out") or record.get("output_tokens"))
    prompt_ms = (timing.get("prompt_ms") or native.get("prefill_ms")
                 or (native.get("prompt_eval_duration") or 0) / 1e6)
    source = "engine" if count else None
    if result["engine"] == "localai":
        # Each cell begins with a one-token health check. Completion order can differ
        # from request order, so only assign an individual engine time for P1.
        samples = [v for v in result.get("server_prefill", []) if v["tokens"] > 1]
        if len(samples) == p and len({s["tokens"] for s in samples}) == 1:
            count, source = samples[0]["tokens"], "server-log"
            if p == 1:
                prompt_ms = samples[0]["ms"]
    if result["engine"] == "strata" and p > 1 and record:
        count, source = record.get("expected_input_tokens"), "sent-ids"
    prefill = count * 1000 / prompt_ms if count and prompt_ms else None
    deltas = record.get("deltas") or []
    ttft = record.get("ttft_s")
    tpot = None
    if len(deltas) > 1 and generated and generated > 1:
        tpot = (deltas[-1][0] - deltas[0][0]) * 1000 / (generated - 1)
    if record.get("outcome") != "ok" or not record.get("done") or result.get("invalid_reason"):
        status = "failed"
    elif count != n or cache or result.get("slots", p) != p:
        status = "mismatch"
    elif generated != 128 or record.get("output_tokens") != 128:
        status = "short"
    else:
        status = "ok"
    return dict(status=status, input_tokens=count, input_source=source,
                output_tokens=generated, retokenized_tokens=record.get("output_tokens"),
                cached_tokens=cache,
                ttft_ms=ttft * 1000 if ttft is not None else None,
                tpot_ms=tpot, decode_tps=1000 / tpot if tpot else None,
                prefill_tps=prefill)


def ingest(root, device, weights, mode):
    for path in sorted(root.rglob("pp*-p*-r*/result.json")):
        result = read(path)
        folder = path.parent
        match = re.fullmatch(r"pp(\d+)-p(\d+)-r(\d+)", folder.name)
        if not match:
            continue
        n, p, rep = map(int, match.groups())
        engine = result["engine"]
        interface = INTERFACES[engine]
        summary = read(folder / "summary.json")
        wall = summary.get("phases", {}).get("trace", {}).get("wall_s")
        phase = folder if engine == "strata" else folder / "phase"
        for index in range(p):
            record = read(phase / "trace" / str(index) / "record.json")
            info = extract(result, record, n, p)
            if engine == "localai" and p > 1 and index == 0:
                times = [s["ms"] for s in result.get("server_prefill", []) if s["tokens"] == n]
                if len(times) == p:
                    info["burst_prompt_ms"] = times
            yield dict(device=device, engine=engine,
                       weights="Balanced+PLE-Q8_0" if engine == "strata" else weights,
                       mode=mode, interface=interface, prompt_tokens=n, concurrency=p,
                       rep=rep, request=index, wall_s=wall,
                       **info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--device", required=True)
    parser.add_argument("--weights", required=True)
    parser.add_argument("--mode", default="off")
    args = parser.parse_args()
    rows = list(ingest(args.root, args.device, args.weights, args.mode))
    if not rows:
        parser.error("No replay results")
    for row in rows:
        print(json.dumps(row, allow_nan=False))
