"""Audit replay directories and export one row per arm, case and repetition."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import sys
from math import ceil
from pathlib import Path
from statistics import median

from workload import CELLS, read_rows

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extended"))
from quality import anomaly

CAPACITY = {"4k-pressure-P32", "mixed-32k", "mixed-original", "osteady8",
            "osteady16", "overload-100k", "recovery-16k"}
ARMS = ("stock", "localai-on", "localai-off")
MODEL = "09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0"


def read(path):
    return json.loads(path.read_bytes())


def quantile(values, q):
    return sorted(values)[ceil(q * len(values)) - 1] if values else None


def timing(rows, wall):
    def ms(key):
        return [r[key] * 1000 for r in rows if r.get(key) is not None]

    ttft = ms("ttft_s")
    tpot = ms("interval_tpot_s")
    elapsed = ms("elapsed_s")
    gaps = [(b[0] - a[0]) * 1000 for r in rows
            for a, b in zip(r["deltas"], r["deltas"][1:])]
    return dict(tok_s=sum(r["output_tokens"] for r in rows) / wall,
                ttft_ms=median(ttft), tpot_ms=median(tpot), latency_ms=median(elapsed),
                p99_latency_ms=quantile(elapsed, .99), gap_p50_ms=median(gaps),
                gap_p99_ms=quantile(gaps, .99), gap_max_ms=max(gaps), gaps=len(gaps),
                **{f"gaps_over_{n}ms": sum(g > n for g in gaps) for n in (100, 150, 200, 400)})


def exact_output(r):
    usage = (r.get("usage") or {}).get("completion_tokens")
    return (r["outcome"] == "ok" and r["output_tokens"] == r["max_tokens"]
            and usage in (None, 0, r["max_tokens"]))


def audit(path, workload, counts, evidence=None):
    result = read(path / "result.json")
    arm, cell = result["arm"].removeprefix("rep-"), result["cell"]
    spec = CELLS[cell]
    row = dict(rep=result["rep"], draft={"off": "none", "A": "MTP"}[result["run"]],
               arm=arm, cell=cell, slots=result["slots"], pool=result["pool_tokens"],
               status=result["status"], expected=len(counts[spec["trace"]]), completed=0,
               at_cap=0, loops=0, input_check="unknown", auxiliary_check="unknown", probe_ok="",
               probe_ms="", label="", reason="")
    issues = []
    if arm not in ARMS:
        issues.append("different API")
    elif (row["slots"], row["pool"]) != (spec["slots"], spec["pool"]):
        issues.append("shape")
    if cell in CAPACITY:
        issues.append("capacity")
    if row["status"] != "ok":
        issues.append("invalid run")
    if not (path / "summary.json").exists():
        row["reason"] = " / ".join(issues + ["no trace"])
        return row, {}
    summary = read(path / "summary.json")
    if summary["invalid_reason"]:
        issues.append("phase failed")
    root = path / "phase" if (path / "phase").exists() else path
    phases = {}
    for phase in ("trace", "incumbents", "prime", "probe"):
        if phase not in spec:
            continue
        requests = read_rows(workload / spec[phase])
        rows = []
        for request, n in zip(requests, counts[spec[phase]], strict=True):
            folder = root / phase / str(request["id"])
            if not (folder / "record.json").exists():
                continue
            r = read(folder / "record.json")
            if (r["expected_input_tokens"] != n or r["max_tokens"] != request["max_tokens"]
                    or r["t"] != request["t"]):
                raise ValueError(f"Different work in {folder}")
            if arm in ARMS:
                body = read(folder / "request.json")
                expected = dict(prompt=request["prompt"], max_tokens=r["max_tokens"], seed=1,
                                stream=True, temperature=0, ignore_eos=True,
                                cache_prompt=cell.startswith("prefix-"),
                                stream_options={"include_usage": True})
                if any(body.get(k) != v for k, v in expected.items()):
                    raise ValueError(f"Different body in {folder}")
            rows.append(r)
        if len(rows) != len(requests):
            issues.append("missing requests")
        phases[phase] = rows
    trace = phases["trace"]
    row["completed"] = sum(r["outcome"] == "ok" for r in trace)
    row["at_cap"] = sum(map(exact_output, trace))
    for r in trace:
        pieces = [piece for _, piece in r["deltas"]]
        if anomaly("".join(pieces), pieces):
            row["loops"] += 1
    if row["loops"]:
        issues.append("repetition")
    if row["completed"] != row["expected"]:
        issues.append("incomplete")
    if row["at_cap"] != row["expected"]:
        issues.append("output cap")
    if "probe" in phases:
        row["probe_ok"] = int(all(r["outcome"] == "ok" for r in phases["probe"])
                              and bool(phases["probe"]))
        if row["probe_ok"]:
            row["probe_ms"] = summary["probe_recovery_s_from_drain"][0] * 1000
    aux = phases.get("prime", []) + phases.get("incumbents", [])
    row["auxiliary_check"] = "pass" if all(map(exact_output, aux)) else "output cap"
    if not row["auxiliary_check"] == "pass":
        issues.append("auxiliary output")
    all_requests = trace + aux + phases.get("probe", [])
    usage = [(r.get("usage") or {}).get("prompt_tokens") for r in all_requests]
    lengths = [r["expected_input_tokens"] for r in all_requests]
    prefill = [p["tokens"] for p in result.get("server_prefill", [])]
    if usage == lengths and lengths:
        row["input_check"] = "usage"
    elif (arm in ARMS and not any(usage) and prefill[:1] == [1]
          and Counter(prefill[1:]) == Counter(lengths) and lengths):
        row["input_check"] = "prefill log"
    elif arm in ARMS:
        issues.append("input unverified")
    if cell.endswith("-warm"):
        issues.append("cache reuse unverified")
    row["reason"] = " / ".join(dict.fromkeys(issues))
    if evidence is not None:
        for phase, rows in phases.items():
            for r in rows:
                pieces = [piece for _, piece in r["deltas"]]
                item = {key: row[key] for key in ("rep", "draft", "cell", "arm")}
                item.update(phase=phase, request=r["id"], prompt=r["expected_input_tokens"],
                            max_output=r["max_tokens"], output=r["output_tokens"],
                            reported_prompt=(r.get("usage") or {}).get("prompt_tokens"),
                            reported_output=(r.get("usage") or {}).get("completion_tokens"),
                            outcome=r["outcome"], at_cap=int(exact_output(r)),
                            loop=int(bool(anomaly("".join(pieces), pieces))))
                if phase == "trace" and not issues:
                    item.update(ttft_ms=round(1000 * r["ttft_s"], 4),
                                tpot_ms=round(1000 * r["interval_tpot_s"], 4),
                                latency_ms=round(1000 * r["elapsed_s"], 4),
                                wall_s=round(summary["phases"]["trace"]["wall_s"], 8))
                evidence.append(item)
    if issues:
        return row, {}
    metrics = timing(trace, summary["phases"]["trace"]["wall_s"])
    metrics["prefill_tok_s"] = ""
    if not aux and prefill[:1] == [1] and Counter(prefill[1:]) == Counter(lengths):
        speeds = [p["tokens"] * 1000 / p["ms"] for p in result["server_prefill"][1:] if p["ms"] > 0]
        if len(speeds) == len(trace):
            metrics["prefill_tok_s"] = median(speeds)
    return row, metrics


def gate(records):
    groups = defaultdict(list)
    for row, metrics in records:
        groups[row["rep"], row["draft"], row["cell"]].append((row, metrics))
    for _, group in sorted(groups.items()):
        valid = Counter(r["arm"] for r, _ in group if not r["reason"]) == Counter(ARMS)
        for row, metrics in sorted(group, key=lambda x: x[0]["arm"]):
            if valid and not row["reason"]:
                row["label"] = "matched"
                row.update(metrics)
            else:
                row["label"] = "counts"
                row["reason"] = row["reason"] or "other arm excluded"
            yield {k: round(v, 4) if isinstance(v, float) else v for k, v in row.items()}


def export(rows, filename):
    rows = list(rows)
    if not rows:
        raise ValueError("No replay results")
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with filename.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def check_gb10(directory):
    arm = directory.name.removeprefix("rep-")
    if arm not in ARMS:
        return
    files = read(directory.parent / "preflight.json")["files"]
    if files["model"]["sha256"] != MODEL or not all(f["ok"] for f in files.values()):
        raise ValueError("Unverified files")
    servers = list(directory.glob("_server-*/startup.json"))
    if not servers:
        raise ValueError("Missing server logs")
    for path in servers:
        server = read(path)
        layout = server["layout"]
        if (server["status"] != "started" or server["gate_warn"]
                or layout["n_slots"] != server["slots"]
                or layout["n_ctx_slot"] < server["pool_tokens"]
                or layout["kv_unified"] != "true"):
            raise ValueError(f"Unexpected server configuration in {path}")
        if arm != "stock":
            log = next(path.parent.glob("server-s*.log")).read_bytes()
            mode = b"on, prefill budget=-1 " if arm == "localai-on" else b"off, prefill budget=0 "
            if b"paged serving: " + mode not in log:
                raise ValueError(f"Missing paging mode in {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("workload", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--requests", type=Path)
    args = parser.parse_args()
    counts = read(args.workload / "counts.json")
    results = sorted(f.parent for f in args.raw.rglob("result.json"))
    for directory in sorted(args.raw.glob("*/*/rep-*")):
        check_gb10(directory)
    evidence = [] if args.requests else None
    rows = list(gate(audit(path, args.workload, counts, evidence) for path in results))
    export(rows, args.output)
    if evidence:
        keys = ("rep", "draft", "cell", "arm")
        matched = {tuple(r[k] for k in keys) for r in rows if r["label"] == "matched"}
        for r in evidence:
            if tuple(r[k] for k in keys) not in matched:
                for field in ("ttft_ms", "tpot_ms", "latency_ms", "wall_s"):
                    r.pop(field, None)
        export(sorted(evidence, key=lambda r: tuple(r[k] for k in keys)), args.requests)


if __name__ == "__main__":
    main()
