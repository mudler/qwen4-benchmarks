"""Export only numeric measurements and public labels from replay directories."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from quality import anomaly

INTERFACES = {"stock": "completions", "localai": "completions",
              "ollama": "generate", "strata": "native"}


def read(path):
    return json.loads(path.read_text()) if path.exists() else {}


def admission_times(folder, records):
    """Match native admission events by monotonic interval, then by batch member."""
    if not all(r.get("sent") and r.get("terminal") for r in records):
        return {}
    first = min(r["sent"] for r in records)
    last = max(r["terminal"] for r in records)
    files = [folder.parent / "events.log", *folder.parent.glob("_server-*/events.log")]
    by_id = {}
    for path in files:
        if not path.is_file():
            continue
        done = None
        for line in path.read_text().splitlines():
            fields = line.split()
            if len(fields) < 3 or not first <= float(fields[0]) <= last:
                continue
            if fields[1] == "DONE":
                done = fields[1:]
            elif fields[1] == "BDONE" and int(fields[2]) in by_id:
                by_id[int(fields[2])]["n_out"] = int(fields[3])
                if len(fields) > 5:
                    by_id[int(fields[2])]["decode_ms"] = float(fields[5])
            elif fields[1] == "BADM" and fields[3] == "1" and done:
                k = int(fields[2])
                seen = int(done[2])
                fresh = int(done[14]) if len(done) >= 15 else seen - int(done[8])
                by_id[k] = dict(n_prompt=seen, prefill_ms=float(done[3]),
                                prompt_eval_cached_count=seen - fresh,
                                accepted=int(done[6]), offered=int(done[7]))
                done = None
    return by_id


def extract(result, record, n, p, tokenizer=None):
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
    if result["engine"] == "strata" and p == 1 and native.get("raw_done"):
        fields = native["raw_done"].split()
        if len(fields) >= 9:
            cache = count - int(fields[14]) if len(fields) >= 15 else int(fields[8])
    if result["engine"] == "strata" and p > 1 and record and not count:
        count, source = record.get("expected_input_tokens"), "sent-ids"
    prefill = count * 1000 / prompt_ms if count and prompt_ms and not cache else None
    deltas = record.get("deltas") or []
    ttft = record.get("ttft_s")
    tpot = None
    if len(deltas) > 1 and generated and generated > 1:
        tpot = (deltas[-1][0] - deltas[0][0]) * 1000 / (generated - 1)
    # Adjacent pieces can merge on retokenization. Require the generation
    # counter and a stream of 128 nonempty pieces ending at the cap.
    capped = (native.get("eval_count") == len(deltas) == 128
              and record.get("finish") == "length")
    if record.get("outcome") != "ok" or not record.get("done") or result.get("invalid_reason"):
        status = "failed"
    elif result["engine"] == "strata" and (native.get("accepted") or native.get("offered")):
        status = "mismatch"
    elif count != n or cache or result.get("slots", p) != p:
        status = "mismatch"
    elif generated != 128 or (record.get("output_tokens") != 128 and not capped):
        status = "short"
    else:
        status = "ok"
    text = "".join(delta for _, delta in deltas)
    if result["engine"] == "strata":
        text = tokenizer.decode([int(token[1:-1]) for _, token in deltas],
                                skip_special_tokens=False) if tokenizer else None
    checksum = hashlib.sha256(text.encode()).hexdigest() if text else None
    stream = {}
    reason = anomaly(text, (token for _, token in deltas))
    if reason:
        stream["anomaly"] = reason
        if status == "ok":
            status = "degenerate"
    if result["engine"] == "strata":
        stream.update(server_decode_ms=native.get("decode_ms"))
    if result["engine"] == "ollama":
        stream.update(stream_deltas=len(deltas), finish=record.get("finish"))
    return dict(status=status, input_tokens=count, input_source=source, **stream,
                output_sha256=checksum,
                output_tokens=generated, retokenized_tokens=record.get("output_tokens"),
                cached_tokens=cache,
                ttft_ms=ttft * 1000 if ttft is not None else None,
                tpot_ms=tpot, decode_tps=1000 / tpot if tpot else None,
                prefill_tps=prefill)


def ingest(root, device, weights, mode, tokenizer=None):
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
        records = [read(phase / "trace" / str(i) / "record.json") for i in range(p)]
        if p > 1 and engine == "strata":
            admissions = admission_times(folder, records)
            for i, metrics in admissions.items():
                records[i]["native"] = metrics
        for index, record in enumerate(records):
            info = extract(result, record, n, p, tokenizer)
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
    parser.add_argument("--tokenizer", help="Decode native output IDs before hashing")
    args = parser.parse_args()
    tokenizer = None
    if args.tokenizer:
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file(args.tokenizer)
    rows = list(ingest(args.root, args.device, args.weights, args.mode, tokenizer))
    if not rows:
        parser.error("No replay results")
    for row in rows:
        print(json.dumps(row, allow_nan=False))
