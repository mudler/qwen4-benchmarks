"""Export validated bursts without prompts, generated text or raw log messages."""

import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
EXTENDED = HERE.parent / "extended"
MODEL_FILES = {"apex": "v2.gguf", "q8": "Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf"}
MODELS = {
    "apex": {
        "repo": "mudler/Qwen4-35B-A3B-APEX-GGUF",
        "revision": "17f573d037559d453433d03d220db4be3222565b",
        "hashes": ["09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0"],
    },
    "q8": {
        "repo": "unsloth/Qwen4-35B-A3B-GGUF",
        "revision": "3260a77d6f04ad2a5b227b1915b6a1d148140fad",
        "hashes": [
            line.split()[0] for line in (EXTENDED / "rtx5090/q8.sha").read_text().splitlines()
        ],
    },
}
PATTERN = re.compile(
    rb"slot print_timing: id\s+\d+ \| task\s+\d+ \|\s*(prompt )?eval time ="
    rb"\s*([0-9.]+) ms /\s*(\d+) tokens"
)


def validate(condition, message):
    if not condition:
        raise ValueError(message)


def measure(record, log, slots):
    values = record["values"]
    region = log[record["start"] : record["stop"]]
    prompt, decode = [], []
    for phase, ms, tokens in PATTERN.findall(region):
        (prompt if phase else decode).append((int(tokens), float(ms)))
    validate(len(values) == len(prompt) == len(decode) == slots, "incomplete counters")
    validate(all(n == 128 for n, _ in decode), "short output")
    cached = 0
    if slots == 1 and record["pp"] == 16384 and prompt[0][0] == 14336:
        details = values[0].get("usage", {}).get("prompt_tokens_details", {})
        validate(
            details.get("cached_tokens") == 2048
            and b"task.n_tokens = 16384" in region
            and b"restored context checkpoint" in region
            and b"cached n_tokens = 2048" in region,
            "unverified prompt reuse",
        )
        cached = 2048
    validate(all(n + cached == record["pp"] for n, _ in prompt), "prompt count mismatch")
    for v in values:
        validate(v["start"] <= v["first"] < v["last"] <= v["end"], "timestamp order")
        validate(
            v["sha"] == hashlib.sha256("".join(v["pieces"]).encode()).hexdigest(), "response hash"
        )
    draft = re.findall(rb"(\d+) accepted /\s*(\d+) generated", region)
    duration = max(v["end"] for v in values) - min(v["start"] for v in values)
    before, after = record["before"], record["after"]
    read = None
    if "read_bytes" in before and "read_bytes" in after:
        read = after["read_bytes"] - before["read_bytes"]
    return {
        "rep": record["rep"],
        "evaluated_input_tokens": prompt[0][0],
        "cached_input_tokens": cached,
        "output_tokens": decode[0][0],
        "aggregate_tps": 128 * slots / duration,
        "ttft_ms": 1000 * median(v["first"] - v["start"] for v in values),
        "decode_tps": median(127 / (v["last"] - v["first"]) for v in values),
        "prefill_tps": median(n * 1000 / ms for n, ms in prompt),
        "accepted": sum(int(a) for a, _ in draft) if draft else None,
        "proposed": sum(int(p) for _, p in draft) if draft else None,
        "draft_counters": len(draft),
        "read_bytes": read,
        "hashes": [v["sha"] for v in values],
        "chunks": [len(v["pieces"]) for v in values],
    }


def collect(root, device):
    for file in sorted((root / "runs").glob("*/config.json")):
        name = file.parent.name
        model, streams, pair, arm, attempt = name.removesuffix("-long").split("-")
        cfg = json.loads(file.read_text())
        slots = cfg["slots"]
        validate(
            cfg["weights"] == model and cfg["arm"] == arm and streams == f"p{slots}",
            "configuration",
        )
        validate(
            model in MODEL_FILES and arm in ("master", "release") and pair in ("a", "b"), "case"
        )
        validate(slots in (1, 4, 8) and attempt in ("1", "2"), "launch")
        expected = (HERE / "qwen4.yaml").read_text().replace("parallel:1", f"parallel:{slots}")
        expected = expected.replace("v2.gguf", MODEL_FILES[model])
        validate((file.parent / "model.yaml").read_text() == expected, "model settings")
        single = slots == 1 and model == "apex"
        standalone = name.endswith("-long")
        if standalone:
            validate(single and cfg["lengths"] == [16384], "standalone workload")
        elif single:
            validate(cfg["lengths"] in ([512, 4096, 16384], [512, 4096]), "workload")
        else:
            validate(cfg["lengths"] == [512], "short workload")
        guard = json.loads((root / f"{name}-guard.json").read_text())
        validate(guard["name"] == name, "monitor")
        records = [json.loads(v) for v in (file.parent / "results.jsonl").read_text().splitlines()]
        memory = [json.loads(v) for v in (file.parent / "mem.jsonl").read_text().splitlines()]
        peak_swap = max((v["VmSwap"] for v in memory if "VmSwap" in v), default=None)
        log = (file.parent / "server.log").read_bytes()
        for prompt in cfg["lengths"]:
            bursts, errors = [], []
            if guard["peak_other_cpu_cores"] >= 1 or guard["peak_other_gpu_processes"]:
                errors.append("interference")
            if guard["exit_status"]:
                errors.append("trial failed")
            for r in records:
                if r["pp"] == prompt:
                    try:
                        bursts.append(measure(r, log, slots))
                    except ValueError as exc:
                        errors.append(str(exc))
            if [r["rep"] for r in bursts] != [0, 1, 2, 3]:
                errors.append("incomplete")
            sequence = "standard"
            if prompt == 16384:
                sequence = "standalone" if standalone else "after_4096"
            if sequence != "after_4096" and any(v["cached_input_tokens"] for v in bursts):
                errors.append("unexpected cached tokens")
            yield {
                "device": device,
                "sequence": sequence,
                "plain_selected": b"spec_auto: chose plain decoding" in log,
                "draft_resumed": b"spec_auto: switched to drafting" in log,
                "mtp": b"adding speculative implementation 'draft-mtp'" in log,
                "draft_limit": sorted(
                    set(map(int, re.findall(rb"spec common_specu: - n_max=(\d+)", log)))
                ),
                "draft_paused": sorted(
                    set(
                        map(
                            int,
                            re.findall(
                                rb"speculative drafting paused at (\d+) decoding streams", log
                            ),
                        )
                    )
                ),
                "draft_active": sorted(
                    set(
                        map(int, re.findall(rb"spec_auto: drafting at (\d+) decoding streams", log))
                    )
                ),
                "model": model,
                "arm": arm,
                "slots": slots,
                "prompt": prompt,
                "pair": pair,
                "attempt": int(attempt),
                "peak_swap_kib": peak_swap,
                "peak_other_cpu_cores": guard["peak_other_cpu_cores"],
                "peak_other_gpu_processes": guard["peak_other_gpu_processes"],
                "values": bursts,
                "errors": errors,
            }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--rtx5090", type=Path)
    parser.add_argument("--thor", type=Path)
    parser.add_argument("--gb10", type=Path)
    parser.add_argument("--date", type=date.fromisoformat, required=True)
    for device in ("rtx5090", "thor", "gb10"):
        parser.add_argument(f"--{device}-date", type=date.fromisoformat)
    args = parser.parse_args()
    launches = []
    versions = {}
    for device, root in (("RTX 5090", args.rtx5090), ("Thor", args.thor), ("GB10", args.gb10)):
        if root is None:
            continue
        for arm in ("master", "release"):
            for key, file in (("sha", "version"), ("pin", "pin")):
                sha = (root / arm / file).read_text().strip()
                validate(re.fullmatch("[0-9a-f]{40}", sha), "malformed revision")
                validate(
                    versions.setdefault(f"{arm}_{key}", sha) == sha, "different device revisions"
                )
        key = device.lower().replace(" ", "")
        measured = getattr(args, key + "_date") or args.date
        launches.extend(dict(v, date=measured.isoformat()) for v in collect(root, device))
    validate(launches, "no launches")
    models = {k: v for k, v in MODELS.items() if any(r["model"] == k for r in launches)}
    data = {
        "date": max(v["date"] for v in launches),
        "units": {
            "aggregate_tps": "output tokens/s per burst",
            "decode_tps": "output tokens/s per stream after first text",
            "prefill_tps": "input tokens/s per stream",
            "ttft_ms": "ms to first text",
            "cold_ttft_ms": "ms to first text on initial load",
        },
        "statistic": "median across bursts of median per-stream values or overall burst rate",
        "release": "v5.2.0",
        **versions,
        "models": models,
        "launches": launches,
    }
    args.out.mkdir(exist_ok=True)
    (args.out / "measurements.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
