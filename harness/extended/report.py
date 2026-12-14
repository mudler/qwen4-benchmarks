"""Generate Markdown tables and standalone SVG plots from sanitized request rows."""
import argparse
import csv
import json
from collections import defaultdict
from html import escape
from pathlib import Path

from findings import APEX, exclusions, highlights, parity, patch_decisions, slug
from summary import summarize
import drafting
from overview import DEVICES, NV, baseline, detail_anchor, families, overview

NAMES = {"localai-patched-llama.cpp": "Patched llama.cpp", "stock": "llama.cpp", "localai": "LocalAI", "ollama": "Ollama", "strata": "Strata",
         "polystrata": "PolyStrata", "basalt": "Basalt", "gb10": "GB10", "thor": "Thor",
         "5090": "RTX 5090", "rtx5090": "RTX 5090"}
COLORS = {"localai": "#18559b", "localai-patched-llama.cpp": "#047568",
          "stock": "#864812", "ollama": "#764bb4", "polystrata": "#125d77",
          "strata": "#873471", "basalt": "#8f4d28"}
DATA = Path(__file__).resolve().parents[2] / "data" / "extended"


def fmt(x):
    return "—" if x is None else f"{x:,.2f}"


def name(x):
    return NAMES.get(x, x)


def chart(title, rows, scaling=False, comparison=False):
    """Two independent zero-based scales. Whiskers cover the repetition range."""
    height = 118 + 39 * len(rows)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" '
             f'viewBox="0 0 1000 {height}" role="img">',
             f'<title>{escape(title)}. Median tokens per second with minimum and maximum.</title>',
             '<rect width="100%" height="100%" fill="#f7fafc"/>',
             '<g font-family="DejaVu Sans,sans-serif" fill="#16293a" font-size="15">']

    def label(x, y, value, style=""):
        parts.append(f'<text x="{x}" y="{y}" {style}>{escape(str(value))}</text>')

    label(18, 30, title, 'font-size="17" font-weight="bold"')
    context = "512 input tokens" if scaling else "One stream"
    label(18, 54, context + " · tokens/s · higher is faster · bars show medians, lines show the full range")
    label(18, 86, "Engine")
    label(238, 86, "Weights" if comparison else "Streams" if scaling else "Prompt", 'text-anchor="end"')
    for i, row in enumerate(rows):
        y = 116 + 39 * i
        label(18, y, name(row["engine"]))
        value = row["concurrency"] if scaling else f'{row["prompt_tokens"]:,}'
        if comparison:
            value = {APEX: "APEX", NV: "NVFP4 GGUF", "NVFP4": "NVFP4 pack"}.get(
                row["weights"], row["weights"].split("+")[0])
        label(238, y, value, 'text-anchor="end"')
    columns = [("prefill_tps", 266, "Prefill"), ("decode_tps", 635, "Decode")]
    if scaling:
        columns = [("throughput_tps", 266, "Total throughput"), ("decode_tps", 635, "Decode per stream")]
    for key, x, caption in columns:
        label(x, 86, caption, 'font-weight="bold"')
        maximum = max((row[key + "_max"] or 0 for row in rows), default=0) or 1
        for i, row in enumerate(rows):
            y = 111 + 39 * i
            label(x + 339, y + 5, fmt(row[key]), 'text-anchor="end"')
            if row[key] is None:
                continue
            color = COLORS.get(row["engine"], "#18559b")
            width, lo, hi = [227 * row[key + suffix] / maximum for suffix in ("", "_min", "_max")]
            parts.append(f'<rect x="{x}" y="{y-9}" width="{width:.2f}" height="18" fill="{color}"/>')
            for stroke, size in (("white", 4), ("#142a3b", 2)):
                parts.append(f'<path d="M{x+lo:.2f} {y}H{x+hi:.2f} M{x+lo:.2f} {y-5}v10 '
                             f'M{x+hi:.2f} {y-5}v10" stroke="{stroke}" stroke-width="{size}"/>')
    return "\n".join(parts + ["</g></svg>", ""])


def generate(files, root):
    files = list(files)
    invalid = set()
    for path in files:
        rejected = path.with_name("invalidated.jsonl")
        if rejected.exists():
            for line in rejected.read_text().splitlines():
                row = json.loads(line)
                invalid.add(tuple(row[k] for k in ("device", "weights", "mode", "interface",
                                                   "engine", "prompt_tokens", "concurrency")))
    requests = [json.loads(line) for path in files
                for line in path.read_text().splitlines() if line.strip()]
    rows = list(summarize(requests))
    if not rows:
        raise ValueError("No measured requests")
    target = root / "data/extended"
    reports = root / "reports"
    charts = root / "charts/extended"
    for folder in (target, reports, charts):
        folder.mkdir(exist_ok=True, parents=True)
    with (target / "summary.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in ("device", "weights", "mode", "interface"))].append(row)
    for device, title in DEVICES.items():
        for weights in families(groups):
            sample = [cells[512, 1] for _, _, cells in baseline(groups, device, weights)
                      if cells.get((512, 1), {}).get("decode_tps")]
            if sample and (weights != NV or any(r["weights"] == NV for r in sample)):
                path = charts / f"{slug(device, weights)}-overview.svg"
                path.write_text(chart(f"{title} · 512 tokens · HTTP and native interfaces differ",
                                      sample, comparison=True))
    paged = (root / "reports" / "paged.md").is_file()
    rtx_path = root / "data" / "draft" / "summary.csv"
    draft_path = root / "data" / "dflash2-drafting" / "runs.csv"
    paired = drafting.generate(root)
    readme = root / "README.md"
    if readme.exists():
        marker = "## Historical GB10 smoke tests"
        _, found, history = readme.read_text().partition(marker)
        if found:
            intro = ["# Qwen4-35B-A3B serving benchmarks", "",
                     *overview(groups, name, fmt, "reports/extended.md", invalid, paged, draft_path, rtx_path, paired),
                     "[Full report](reports/extended.md) · [Request records](data/extended/) · "
                     "[Replay instructions](harness/extended/README.md)", "", marker]
            readme.write_text("\n".join(intro) + history)
    lines = [
        "# Qwen4-35B-A3B serving measurements", "",
        *overview(groups, name, fmt, invalid=invalid, paged=paged, draft_path=draft_path, rtx_path=rtx_path, paired=paired),
        *(patch_decisions() if any(r["mode"] == "hc" for r in rows) else []),
        *highlights(rows, name, fmt),
        "## Technical appendix", "",
        "[Method](#method) · [Limits on comparisons](#limits-on-comparisons) · [All configurations](#coverage)", "",
        "## Method", "",
        "Each request asks for 128 output tokens. P is the number of simultaneous requests.",
        "The appendix tables separate devices, weights, modes, and interfaces. Compare rows only within a group at the same prompt length and P.",
        "Engine settings and memory placement can still differ within a group.", "",
        "Each cell shows the median across at least three measured bursts. The charts show the full range.",
        "For P above one, the client first takes the median across requests in each burst.",
        "Total throughput divides all output tokens by burst time, including prefill.",
        "The engine reports prefill time. TTFT measures the wait for the first output. TPOT measures the interval between subsequent tokens.",
        "Lower TTFT and TPOT are better. Higher token rates are better.", "",
        "In the appendix, a dash marks an unavailable metric or a cell with incomplete or unequal work.",
        "The completed count includes short responses. The valid count requires every request in a burst to pass the work checks.", "",
        "[Method and replay instructions](../harness/extended/README.md) · "
        "[Medians and ranges](../data/extended/summary.csv) · [Request records](../data/extended/)", "",
    ]
    lines += ["## Limits on comparisons", ""]
    lines += exclusions(requests, name)
    lines += parity(requests, name)
    if any(row["device"] == "rtx5090" and row["engine"] == "localai-patched-llama.cpp" and row["concurrency"] == 8 for row in rows):
        lines += ["**RTX 5090 timing overlap.** Package extraction ran during the third eight-stream burst of patched llama.cpp.",
                  "The [concurrent LocalAI API tests](../harness/extended/rtx5090/frontend/README.md) ran separately with no other GPU client observed.",
                  "The table retains the standalone sample. Concurrent text hashes also differ between stock and patched runs.",
                  "A [separate repeat without package extraction](../harness/extended/rtx5090/README.md#repeats) gave 509.80 total tokens/s for stock and 575.21 for patched.",
                  "Six of 24 measured output hashes matched.", ""]
    if any(row["engine"] == "polystrata" for row in rows):
        lines += ["**PolyStrata APEX warmup on RTX 5090.** The 512-token single-stream test showed substantial variation after one warmup.",
                  "Measured prompt times fell from 779.3 to 206.4 to 74.2 ms. Treat the median as unstable.",
                  "A [separate replay](../data/extended/native/rtx5090-polystrata-warmup.jsonl) still varied from 213.4 to 111.4 to 61.5 ms after 12 earlier requests.",
                  "The [native runs](../harness/extended/native/README.md) send token IDs directly.", ""]
    if any(row["engine"] == "polystrata" and row["device"] == "thor" and row["weights"] == "Q8_0" for row in rows):
        lines += ["**PolyStrata Q8_0 startup on Thor.** The expert cache grew from 6,393 to 10,240 entries during the first four single-stream requests.",
                  "At 512 prompt tokens, measured TTFT ranged from 6.85 to 33.31 seconds.",
                  "The [startup record](../harness/extended/native/README.md#thor-q8_0-startup) explains why this scenario cannot establish steady-state performance.", ""]
    if any(r["engine"] == "ollama" and r["device"] == "rtx5090" and r["weights"] == "Q8_0" for r in rows):
        lines += ["**Ollama Q8_0 on RTX 5090.** The server and runner read 31.6 to 476.8 MiB from storage per measured burst.",
                  "The [process counters](../data/extended/rtx5090/ollama/q8/counters.csv) also show swap allocations.", ""]
    if any(r["device"] == "thor" and r["interface"] == "completions" for r in rows):
        lines += ["The [Thor HTTP builds](../data/extended/thor/README.md) target SM 110. Their CUDA code differs from the GB10 builds.", ""]
    if any(row["engine"] == "ollama" for row in rows):
        lines += ["**Ollama prompt reuse.** The first 16,384-token tests with APEX reused 2,048 prompt tokens.",
                  "The tables exclude those runs. [Ollama on RTX 5090](../data/extended/rtx5090/ollama/README.md) reads embeddings on demand.",
                  "Ollama allocates 32,768 tokens per stream. The llama.cpp servers share a 32,768-token pool.", ""]
    lines += ["## Coverage", "",
              "LocalAI includes the HTTP frontend and gRPC backend. Patched llama.cpp runs the server directly with LocalAI patches.",
              "The mode `off` disables drafting. The other modes describe memory placement or an engine setting.", "",
              "| Device | Engine | Weights | Mode | Interface | Valid scenarios |",
              "|---|---|---|---|---|---:|"]
    for (device, weights, mode, interface), group in sorted(groups.items()):
        for engine in sorted({r["engine"] for r in group}):
            tested = [r for r in group if r["engine"] == engine]
            valid = sum(r["decode_tps"] is not None for r in tested)
            section = detail_anchor(device, weights, mode, interface)
            lines.append(f"| {name(device)} | [{name(engine)}](#{section}) | {weights} | {mode} | {interface} | {valid}/{len(tested)} |")
    lines += ["", "A scenario pairs one prompt length with one stream count. The denominator counts recorded scenarios.", ""]
    lines += ["The [Thor ARM release of Strata](../harness/extended/native/README.md#arm-builds-and-q8-weights) failed at the first forward pass because it lacked a compatible GPU kernel.",
              "The Thor results use a source build for SM 110. The table omits configurations that never started.", "",
              "Strata read its lookup table from storage on Thor and the RTX 5090.",
              "The [native placement notes](../harness/extended/native/README.md#placement-and-response-checks-on-the-rtx-5090) describe expert residency and storage use.", "",
              "Native batch prefill timings depend on how the engine admits requests.",
              "Strata reports overlapping prompt times. Basalt reports prompt times for sequential admissions.",
              "Read these as per-request timings. Use total throughput to evaluate the burst.", ""]
    if any(row["device"] == "gb10" for row in rows):
        lines += ["[GB10 settings](../data/extended/gb10/README.md) cover unified memory and the LocalAI API.", ""]
    if any(row["device"] == "rtx5090" for row in rows):
        lines += [
            "The [RTX 5090 tests](../harness/extended/rtx5090/README.md) run on a 32 GiB GPU with 23 GiB of host RAM.",
            "For APEX, `ple-ram` keeps the per-layer embedding table in host memory. The experts fit on the GPU.",
            "The `stream` test limits the expert cache to 16 GiB on the GPU and 4 GiB in host memory.",
            "During each measured burst, the process read 3,198 to 4,075 MiB from storage. Peak swap reached 1,015 MiB.",
            "The `stream20` test uses 20 GiB on the GPU and 3 GiB in host memory. Storage reads ranged from 1,276 to 2,520 MiB per measured request.",
            "Both pilots include disk access and cannot isolate the speed of streaming from RAM.",
            "With APEX weights, the `experts-ram` configuration places four expert layers on the CPU.",
            "The `hc` test enables the fused normalization kernel in patch 0097.",
            "The `index` test enables the lightning indexer in patch 0096.",
            "See the [memory samples](../data/extended/rtx5090/memory.csv) and [kernel checks](../data/extended/rtx5090/checks.jsonl).", ""]
    for (device, weights, mode, interface), group in sorted(groups.items()):
        section = detail_anchor(device, weights, mode, interface)
        title = f"{name(device)} · {weights} · {mode} · {interface}"
        lines += [f'<a name="{section}"></a>', "", f"## {title}", ""]
        group.sort(key=lambda r: (r["concurrency"], r["prompt_tokens"], r["engine"]))
        section = slug(device, weights, mode, interface)
        plots = []
        single = [r for r in group if r["concurrency"] == 1 and (r["decode_tps"] or r["prefill_tps"])]
        if single:
            path = charts / f"{section}.svg"
            path.write_text(chart(title, single))
            plots += [f"[Prefill and decode rates for {title}](../charts/extended/{path.name})", ""]
        scaling = [r for r in group if r["prompt_tokens"] == 512 and r["throughput_tps"]]
        if len({r["concurrency"] for r in scaling}) > 1:
            path = charts / f"{section}-streams.svg"
            path.write_text(chart(title, scaling, scaling=True))
            plots += [f"[Throughput and per-stream decode rates for {title}](../charts/extended/{path.name})", ""]
        lines += [
            "| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for row in group:
            rates = [fmt(row[k]) for k in ("prefill_tps", "ttft_ms", "tpot_ms", "decode_tps", "throughput_tps")]
            lines.append(f'| {name(row["engine"])} | {row["prompt_tokens"]:,} | {row["concurrency"]} | '
                         f'{row["completed"]}/{row["expected"]} | {row["valid_reps"]}/{row["reps"]} | '
                         + " | ".join(rates) + " |")
        lines.append("")
        lines += plots
    (reports / "extended.md").write_text("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--root", type=Path, default=DATA.parents[1])
    args = parser.parse_args()
    generate(sorted(args.data.rglob("requests.jsonl")), args.root)
