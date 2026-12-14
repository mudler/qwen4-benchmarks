"""Generate paired draft tables from one guarded process per setting."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re

from summary import KEYS, summarize

LABELS = {"APEX-I-Balanced-v2": "APEX", "Balanced+PLE-Q8_0": "Balanced", "Q8_0": "Q8_0", "NVFP4": "NVFP4"}
DEVICES = {"rtx5090": "RTX 5090", "gb10": "GB10", "thor": "Thor"}
ENGINES = {"stock": "llama.cpp", "localai": "LocalAI", "ollama": "Ollama", "polystrata": "PolyStrata",
           "strata": "Strata", "basalt": "Basalt"}


def cells(rows):
    groups = defaultdict(dict)
    trials = {}
    placement = {}
    for row in rows:
        key = tuple(row[k] for k in KEYS)
        device, engine, weights, mode, interface, n, p = key
        index = row["rep"], row["request"]
        pair = device, engine, weights, interface, n, p
        trial = trials.setdefault(pair, row["trial"])
        if device == "rtx5090" and weights == "Q8_0" and engine in ("stock", "localai"):
            layers = row.get("cpu_moe_requested")
            if not isinstance(layers, int) or not 0 <= layers <= 40 or placement.setdefault(pair, layers) != layers:
                raise ValueError(f"Missing or inconsistent CPU expert placement in {pair}")
        if (trial < 1 or row["trial"] != trial or row["context_tokens"] != 32768 or index in groups[key]
                or mode not in ("off", "mtp") or device not in DEVICES
                or engine not in ENGINES or weights not in LABELS
                or (n, p) not in ((512, 1), (4096, 1), (16384, 1), (512, 4), (512, 8))
                or not re.fullmatch("[0-9a-f]{64}", row["output_sha256"])):
            raise ValueError(f"Unexpected trial or duplicate request {key} {index}")
        groups[key][index] = row
    for result in summarize(rows):
        key = tuple(result[k] for k in KEYS)
        device, engine, weights, mode, interface, n, p = key
        group = groups[key]
        if set(group) != {(i, j) for i in range(4) for j in range(p)}:
            raise ValueError(f"Incomplete records for {key}")
        accepted = drafted = 0
        for (i, j), row in group.items():
            a, d = row["accepted"], row["drafted"]
            limit = row["output_tokens"]
            if d is None:
                if a is not None or p == 1 or "burst_counters" not in group[i, 0]:
                    raise ValueError(f"No per-request counters in {key}")
                if j:
                    continue
                a, d = row["burst_accepted"], row["burst_drafted"]
                limit = sum(group[i, slot]["output_tokens"] for slot in range(p))
                if row["burst_counters"] != (p if mode == "mtp" else 0) and row["status"] == "ok":
                    raise ValueError(f"Incomplete burst counters in {key}")
            if not 0 <= a <= min(d, limit) or (mode == "off" and d) or (mode == "mtp" and not d and row["status"] == "ok"):
                raise ValueError(f"Invalid draft counters in {key}")
            if i:
                accepted += a
                drafted += d
        off = groups.get((device, engine, weights, "off", interface, n, p))
        reasons = Counter(r["status"] for (i, _), r in group.items() if i and r["status"] != "ok")
        matches = ""
        if mode == "mtp" and off:
            matches = sum(r["output_sha256"] == off[idx]["output_sha256"] for idx, r in group.items() if idx[0])
        result.update(context_tokens=32768, accepted=accepted, drafted=drafted, matches_off=matches,
                      issues=", ".join(f"{count} {s}" for s, count in sorted(reasons.items())))
        result["cpu_moe_requested"] = group[0, 0].get("cpu_moe_requested", "")
        yield result


def display(row, metric):
    if not row:
        return "—"
    if row["valid_reps"] != 3:
        return "excluded"
    if row[metric] is None:
        return "n/a"
    return f'{row[metric]:,.2f}'


def grouped(rows, device):
    groups = defaultdict(dict)
    for row in rows:
        if row["device"] == device:
            items = groups[row["weights"], row["engine"]]
            key = row["prompt_tokens"], row["concurrency"], row["mode"]
            if key in items:
                raise ValueError(f"Mixed interfaces for {key}")
            items[key] = row
    for engine in ENGINES:
        weights = {"basalt": "NVFP4", "strata": "Balanced+PLE-Q8_0"}.get(engine, "APEX-I-Balanced-v2")
        yield engine, f"{ENGINES[engine]} · {LABELS[weights]}", groups[weights, engine]
    if any(weights == "Q8_0" for weights, _ in groups):
        for engine in ("stock", "localai", "ollama", "polystrata"):
            yield engine, f"{ENGINES[engine]} · Q8_0", groups["Q8_0", engine]


def compact(rows, device, link):
    if not any(row["device"] == device for row in rows):
        return []
    title = DEVICES[device]
    lines = [f"### {title} drafting at one, four and eight streams", "",
             "Each request uses 512 prompt tokens, a 128-token output limit and a 32,768-token context setting.",
             "One stream shows decode tokens/s. Four and eight show total output tokens/s including prefill.",
             "MTP uses multi-token prediction. A dash means no verified result. Strata supports MTP at one stream only.", "",
             "| Engine · weights | 1 off | 1 MTP | 4 off | 4 MTP | 8 off | 8 MTP |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for engine, label, items in grouped(rows, device):
        if not items:
            reason = "unsupported on Thor" if device == "thor" and engine == "basalt" else "no verified run"
            label += f"<br>{reason}"
        values = []
        for p in (1, 4, 8):
            for mode in ("off", "mtp"):
                if engine == "strata" and p > 1 and mode == "mtp":
                    values.append("unsupported")
                else:
                    values.append(display(items.get((512, p, mode)), "decode_tps" if p == 1 else "throughput_tps"))
        lines.append("| " + label + " | " + " | ".join(values) + " |")
    placements = defaultdict(list)
    for engine in ("stock", "localai"):
        counts = {r["concurrency"]: r["cpu_moe_requested"] for r in rows
                  if r["device"] == device and r["engine"] == engine and r.get("cpu_moe_requested", "") != ""}
        if counts:
            settings = ", ".join(f"{count} at {slots} stream" + ("s" if slots > 1 else "")
                                 for slots, count in sorted(counts.items()))
            placements[settings].append(ENGINES[engine])
    for settings, engines in placements.items():
        names = " and ".join(engines)
        lines.extend(["", f"With Q8_0, {names} requested CPU expert layers in both modes ({settings}). "
                      "Guest CPU steal varied across runs."])
    return lines + ["", f"[Draft counts, text matches, long prompts and exclusions]({link}#{title.lower().replace(' ', '-')})", ""]


def details(rows, device):
    lines = [f"## {DEVICES[device]}", "",
             "| Engine · weights | Prompt | Streams | Mode | Valid bursts | Prefill | TTFT | Decode | Total | Accepted / offered | Text matches | Issues |",
             "|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for engine, label, items in grouped(rows, device):
        if not items:
            reason = "unsupported on Thor" if device == "thor" and engine == "basalt" else "no verified run"
            lines.append(f"| {label} | " + "— | " * 10 + f"{reason} |")
        for (n, p, mode), r in sorted(items.items(), key=lambda pair: (pair[0][:2], pair[0][2] != "off")):
            rates = [display(r, k) for k in ("prefill_tps", "ttft_ms", "decode_tps", "throughput_tps")]
            counts = f'{r["accepted"]:,} / {r["drafted"]:,}' if mode == "mtp" else "—"
            matches = f'{r["matches_off"]}/{r["expected"]}' if r["matches_off"] != "" else "—"
            lines.append(f'| {label} | {n:,} | {p} | {"MTP" if mode == "mtp" else "Off"} | {r["valid_reps"]}/3 | '
                         + " | ".join(rates) + f' | {counts} | {matches} | {r["issues"] or "—"} |')
    return lines + [""]


def generate(root):
    data = root / "data/draft/http-native"
    sources = sorted(data.glob("*/*.jsonl"))
    if not sources:
        return []
    rows = list(cells([json.loads(s) for path in sources for s in path.read_text().splitlines()]))
    with (data / "summary.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report = root / "reports/drafting.md"
    start, stop = "<!-- draft tables -->", "<!-- end draft tables -->"
    before, remaining = report.read_text().split(start)
    _, after = remaining.split(stop)
    lines = [line for device in DEVICES if any(r["device"] == device for r in rows)
             for line in details(rows, device)]
    report.write_text(before + start + "\n\n" + "\n".join(lines) + "\n" + stop + after)
    return rows
