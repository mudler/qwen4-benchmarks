"""Recalculate the release table from sanitized per-launch measurements."""

import argparse
import json
import math
from pathlib import Path
from statistics import median

from report import render

METRICS = ("aggregate_tps", "decode_tps", "ttft_ms", "prefill_tps")
ARMS = ("release", "master")


def compute(group, key):
    by_arm = {arm: {} for arm in ARMS}
    for launch in group:
        if launch["errors"]:
            continue
        arm = by_arm[launch["arm"]]
        pair = launch["pair"]
        if pair not in ("a", "b") or pair in arm:
            raise ValueError(f"Unexpected or duplicate successful launch in {key}")
        if [v["rep"] for v in launch["values"]] != [0, 1, 2, 3]:
            raise ValueError(f"Incomplete launch in {key}")
        for value in launch["values"]:
            n, cached = value["evaluated_input_tokens"], value["cached_input_tokens"]
            if n + cached != key["prompt"] or value["output_tokens"] != 128:
                raise ValueError(f"Unexpected token count in {key}")
            if cached and (key["sequence"] != "after_4096" or cached != 2048):
                raise ValueError(f"Unexpected prompt reuse in {key}")
            if len(value["hashes"]) != key["slots"]:
                raise ValueError(f"Missing output in {key}")
            if not all(math.isfinite(value[m]) and value[m] > 0 for m in METRICS):
                raise ValueError(f"Invalid rates in {key}")
        arm[pair] = launch["values"]
    complete = sorted(by_arm["release"].keys() & by_arm["master"].keys())
    cached = {v["cached_input_tokens"] for arm in by_arm.values() for p in complete for v in arm[p]}
    if len(cached) > 1:
        raise ValueError(f"Different prompt work across matched launches in {key}")
    for arm, launches in by_arm.items():
        errors = [
            f"{r['pair']}.{r['attempt']} {', '.join(r['errors'])}"
            for r in group
            if r["arm"] == arm and r["errors"]
        ]
        if len(complete) != 2:
            errors.append("missing matched pair")
        warm = [v for pair in complete for v in launches[pair][1:]]
        cold = [launches[p][0] for p in complete if key["prompt"] == 512]
        matches = sum(
            x == y
            for pair in complete
            for a, b in zip(by_arm["release"][pair][1:], by_arm["master"][pair][1:])
            for x, y in zip(a["hashes"], b["hashes"], strict=True)
        )
        row = dict(
            **key,
            arm=arm,
            output=128,
            cached_input_tokens=next(iter(cached), None),
            evaluated_input_tokens=key["prompt"] - next(iter(cached)) if cached else None,
            mtp_observed=all(r.get("mtp") for r in group if r["arm"] == arm and not r["errors"])
            if complete
            else None,
            launches=len(complete),
            warm_n=len(warm),
            warm_text_matches=matches if warm else None,
            warm_text_pairs=len(warm) * key["slots"],
            status="ok" if len(complete) == 2 else "partial" if complete else "failed",
            cold_ttft_ms=round(median(v["ttft_ms"] for v in cold), 4) if cold else None,
            errors=errors,
        )
        for field in ("draft_limit", "draft_active", "draft_paused"):
            row[field] = sorted(
                {
                    n
                    for r in group
                    if r["arm"] == arm and r["pair"] in complete and not r["errors"]
                    for n in r.get(field, [])
                }
            )
        for metric in METRICS:
            row[metric] = round(median(v[metric] for v in warm), 4) if warm else None
        for counter in ("accepted", "proposed"):
            values = [v[counter] for v in warm]
            row[counter] = sum(values) if values and None not in values else None
        yield row


def summarize(data):
    groups = {}
    for run in data["launches"]:
        key = {k: run[k] for k in ("device", "model", "slots", "prompt")}
        key["sequence"] = run.get("sequence", "standard")
        key["date"] = run.get("date", data.get("date"))
        groups.setdefault(tuple(key.items()), []).append(run)
    rows = []
    for group, records in sorted(groups.items()):
        rows.extend(compute(records, dict(group)))
    for row in rows:
        arm = row["arm"]
        row.update(
            localai_sha=data.get(f"{arm}_sha"),
            llama_cpp_pin=data.get(f"{arm}_pin"),
            interface="POST /v1/completions (streaming)",
            context=32768,
            drafting="automatic (no override)",
            verified_lengths=bool(row["warm_n"]),
            role="baseline" if arm == "release" else "current",
        )
    return {
        **{k: v for k, v in data.items() if k != "launches"},
        "rows": [r for r in rows if r["sequence"] != "after_4096"],
        "checkpoint_rows": [r for r in rows if r["sequence"] == "after_4096"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    data = json.loads((args.directory / "measurements.json").read_text())
    report = summarize(data)
    document = render(data, report)
    file = args.directory / "summary.json"
    if args.check:
        if report != json.loads(file.read_text()):
            raise SystemExit("Summary differs from measurements")
        path = args.report or (args.directory.resolve().parents[1] / "reports/release.md")
        if document != path.read_text():
            raise SystemExit("Report differs from measurements")
    else:
        if args.report:
            args.report.write_text(document)
        file.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    for row in report["rows"]:
        print(*(row[k] for k in ("device", "model", "slots", "prompt", "arm", "status", *METRICS)))
