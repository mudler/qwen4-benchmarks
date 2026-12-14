"""Cross-check Basalt events, preserve observed dispatch and compare matched prompts."""
import csv
from collections import Counter
import contextlib
import io
import json
from pathlib import Path
import re
from statistics import median
import sys

ARMS = ("flat", "grouped", "mmq", "chunks")


def events(path, tokenizer):
    import check
    trial, arm = path.stem.split("-")
    guard = json.loads(path.with_name(path.stem + "-guard.json").read_text())
    assert guard["exit_status"] == guard["peak_other_gpu_processes"] == 0
    assert guard["peak_other_cpu_cores"] < 1
    capture = io.StringIO()
    with contextlib.redirect_stdout(capture):
        check.validate(path, tokenizer)
    rows = [json.loads(line) for line in capture.getvalue().splitlines()]
    assert len(rows) == 16
    log = path.with_suffix(".log").read_text()
    startup, body = re.split(r"\d+\.\d+ READY 32768 stop", log)
    limit = int(re.search(r"prompt chunks stream every expert from (\d+) tokens", startup)[1])
    experts = int(re.search(r"expert cache (\d+) slots", startup)[1])
    ring = re.search(r"prompt chunk auto: (\d+) tokens, a (\d+)-slot ring", startup)
    borrow = re.search(r"prompt path borrows (\d+) CUDA0 cache slots", startup)
    records = re.split(r"\d+\.\d+ DONE (.*)", body)
    assert len(records) == len(rows) * 2 + 1 and "Q4PATH" not in records[-1]
    for i, row in enumerate(rows):
        section, done = records[2*i:2*i+2]
        markers = re.findall(r"Q4PATH t=(\d+) layer=(\d+) stream=(\d+) ring=(\d+) tma=(\d+) route=(\w+)", section)
        assert markers and len(markers) % 40 == 0
        chunks = []
        for start in range(0, len(markers), 40):
            group = markers[start:start+40]
            assert [int(event[1]) for event in group] == list(range(40))
            sizes = {int(event[0]) for event in group}
            assert len(sizes) == 1
            chunks.append(sizes.pop())
        assert row["input_tokens"] == row["prompt_tokens"]
        assert sum(chunks) == row["input_tokens"] - 1
        assert row["cached_tokens"] == 0
        row.update(trial=int(trial), arm=arm, prompt_ms=float(done.split()[2]),
                   dispatched_tokens=sum(chunks), dispatched_tps=sum(chunks)*1000/float(done.split()[2]),
                   chunks=chunks, paths=dict(Counter(event[5] for event in markers)),
                   stream_all_layers=sum(int(event[2]) for event in markers),
                   observed_ring=sorted({int(event[3]) for event in markers}),
                   flat_tma_layers=sum(int(event[4]) for event in markers),
                   stream_min=limit, expert_slots=experts,
                   auto_limit=int(ring[1]) if ring else None,
                   ring_slots=int(ring[2]) if ring else None,
                   borrow_slots=int(borrow[1]) if borrow else None,
                   other_cpu_peak=guard["peak_other_cpu_cores"],
                   other_gpu_peak=guard["peak_other_gpu_processes"])
        yield row


def summarize(rows, out):
    # Remove the same prompts across all conditions if any response fails checks.
    skipped = {(r["prompt_tokens"], r["rep"]) for r in rows if r["status"] != "ok"}
    keys = [(r["trial"], r["prompt_tokens"], r["rep"], r["arm"]) for r in rows]
    assert len(keys) == len(set(keys)) == 16 * len(ARMS) * 4
    idx = dict(zip(keys, rows))
    summary, comparisons = [], []
    for n in (512, 4096, 16384):
        reps = [rep for rep in range(1, 8 if n == 4096 else 4) if (n, rep) not in skipped]
        assert len(reps) >= 3
        rounds = range(1, 5)

        def ratios_by_round(ref, other):
            return [median(idx[t, n, rep, other]["prompt_ms"] / idx[t, n, rep, ref]["prompt_ms"]
                           for rep in reps) for t in rounds]

        for ref, test in (("flat", "grouped"), ("flat", "mmq"), ("flat", "chunks"),
                          ("grouped", "mmq"), ("grouped", "chunks")):
            medians = ratios_by_round(ref, test)
            comparisons.append([n, ref, test, *[round(x, 4) for x in medians], round(median(medians), 4)])

        base = [idx[t, n, rep, "flat"] for t in rounds for rep in reps]
        for arm in ARMS:
            records = [idx[t, n, rep, arm] for t in rounds for rep in reps]
            matches = [a["output_sha256"] == b["output_sha256"] for a, b in zip(base, records)]
            ratios = ratios_by_round("flat", arm)
            summary.append(dict(prompt_tokens=n, arm=arm, samples=len(records),
                                reps=" ".join(map(str, reps)), equal_to_default=sum(matches),
                                prompt_ms=median(r["prompt_ms"] for r in records),
                                prefill_tps=median(r["prefill_tps"] for r in records),
                                dispatched_tps=median(r["dispatched_tps"] for r in records),
                                ttft_ms=median(r["ttft_ms"] for r in records),
                                decode_tps=median(r["decode_tps"] for r in records),
                                paired_default_speedup=median(ratios),
                                trial_min=min(ratios), trial_max=max(ratios)))
    with out.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=summary[0].keys(), lineterminator="\n")
        writer.writeheader()
        for row in summary:
            writer.writerow({k: round(v, 4) if isinstance(v, float) else v for k,v in row.items()})

    with out.with_name("contrasts.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["prompt_tokens", "reference", "other", "trial1", "trial2", "trial3", "trial4",
                         "reference_speedup"])
        writer.writerows(comparisons)


if __name__ == "__main__":
    out = Path("results")
    out.mkdir(exist_ok=True)
    data = out / "timings.jsonl"
    if sys.argv[1:] == ["--summary"]:
        rows = [json.loads(line) for line in data.read_text().splitlines()]
    else:
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file("tokenizer.json")
        rows = [row for f in sorted(Path("runs").glob("*.jsonl")) for row in events(f, tokenizer)]
        data.write_text("".join(json.dumps(row) + "\n" for row in rows))
    summarize(rows, out / "summary.csv")
