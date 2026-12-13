"""Generate short, reproducible comparisons for like-for-like measurements."""
import re

APEX = "APEX-I-Balanced-v2"
PATCHED = "localai-patched-llama.cpp"
PLACEMENTS = {APEX: {
    "ple-ram": "PLE in RAM, all experts on GPU",
    "experts-ram": "PLE and four expert layers on CPU",
    "stream20": "20 GiB GPU and 3 GiB host cache",
    "stream": "16 GiB GPU and 4 GiB host cache",
}, "Q8_0": {
    "experts-ram7": "Seven expert layers on CPU, lazy PLE reads",
    "experts-ram": "Nine expert layers on CPU, lazy PLE reads",
    "stream24": "24 GiB GPU and 8 GiB host cache",
}}


def slug(*parts):
    return re.sub(r"[^a-z0-9]+", "-", "-".join(parts).lower()).strip("-")


def highlights(rows, name, fmt):
    """Select the RTX 5090 memory tests without pooling protocols or quantizations."""
    result = []
    for weights in sorted({r["weights"] for r in rows}):
        placement = PLACEMENTS.get(weights, {})
        matches = [r for r in rows if r["weights"] == weights and r["device"] == "rtx5090"
                   and r["interface"] == "completions" and r["prompt_tokens"] == 512
                   and r["concurrency"] == 1 and r["mode"] in placement
                   and r["engine"] in ("stock", PATCHED, "localai")]
        if not matches:
            continue
        result += [f"## RTX 5090 memory placement with {weights}", ""]
        by_mode = {r["mode"]: r for r in matches if r["engine"] == PATCHED}
        if weights == APEX and {"ple-ram", "experts-ram"} <= set(by_mode):
            resident = by_mode["ple-ram"]
            cpu = by_mode["experts-ram"]
            if resident["decode_tps"] and cpu["decode_tps"]:
                result += [
                    "On this 32 GiB GPU, the APEX model fits with all experts on the GPU if the per-layer embedding table (PLE) stays in host RAM.",
                    f"That configuration decoded **{fmt(resident['decode_tps'])} tokens/s** in the patched standalone server.",
                    f"Moving four expert layers to the CPU reduced the median to **{fmt(cpu['decode_tps'])} tokens/s**.",
                    "For this model and memory budget, try moving the PLE table first.", ""]
        if weights == "Q8_0":
            result += [
                "**The initial Q8_0 runs cannot isolate the effect of the LocalAI API.**",
                "The VM lost 1.355% to 3.541% of CPU time to other workloads during the stock runs and at most 0.023% during the API runs.",
                "The first patched run lacks CPU contention samples for the 512-token prompt.",
                "A [separate repeat](../data/extended/rtx5090/q8/diagnostics-summary.csv) at 512 tokens changed stock decode from 20.92 to 34.57 tokens/s.",
                "Patched decode changed from 20.83 to 17.03 tokens/s. This placement was sensitive to run conditions.",
                "The standalone servers disabled weight repacking. The gRPC service used its default.",
                "The [repack diagnostic](../harness/extended/rtx5090/README.md#q8_0-controls) could not confirm a repack kernel on this x86 host.",
                "See the [CPU scheduling notes](../harness/extended/rtx5090/README.md#cpu-scheduling-and-comparisons) and [samples](../data/extended/rtx5090/q8/steal.csv).", ""]
        result += ["One stream, 512 prompt tokens, 128 generated tokens. All rates are medians.",
                   "Prefill measures prompt processing. TTFT measures the wait for the first output token.", "",
                   "| Engine | Placement | Prefill tok/s | TTFT ms | Decode tok/s |",
                   "|---|---|---:|---:|---:|"]
        modes = list(placement)
        for row in sorted(matches, key=lambda r: (modes.index(r["mode"]), r["engine"])):
            result.append(f'| {name(row["engine"])} | {placement[row["mode"]]} | '
                          f'{fmt(row["prefill_tps"])} | {fmt(row["ttft_ms"])} | {fmt(row["decode_tps"])} |')
        result.append("")
        if any(r["engine"] == "localai" for r in matches):
            result += ["LocalAI includes its HTTP and gRPC services. Patched llama.cpp runs the server directly."]
        if weights == APEX and "stream" in by_mode:
            result += ["The streaming runs read data from storage. The 16 GiB GPU cache run also used swap."]
            result += ["The [direct I/O counters](../data/extended/rtx5090/stream.csv) cover the entire server lifetime, including warmup.",
                       "Large batches read 25.76 GiB and 22.03 GiB respectively for the 16 GiB and 20 GiB GPU caches."]
        if weights == "Q8_0" and "experts-ram7" in by_mode:
            result += ["Moving two expert layers back to the GPU changed all three measured output hashes at 512 tokens."]
        if weights == "Q8_0" and "stream24" in by_mode:
            result += ["The 24 GiB GPU cache run used [direct I/O](../data/extended/rtx5090/q8/stream.csv).",
                       "The three measured bursts read 5,553, 5,182 and 3,890 MiB from storage."]
        memory = "q8/memory.csv" if weights == "Q8_0" else "memory.csv"
        result += ["See the [build and run commands](../harness/extended/rtx5090/README.md) and "
                   f"[memory measurements](../data/extended/rtx5090/{memory}).", ""]
    return result


def patch_decisions():
    """Summarize the separate APEX switch experiments, which use six samples."""
    return [
        "## CUDA patch decisions", "",
        "**Keep the existing defaults for this APEX model on the RTX 5090.**",
        "These tests use the patched standalone server. The one-stream tests repeat three prompts twice at each length.",
        "Controls A, B and C run with the default settings. A download overlapped the early runs.",
        "Control A used up to 825 MiB of swap. Small differences from this control need a clean repeat.", "",
        "| Patch | Observation | Decision for this workload |",
        "|---|---|---|",
        "| 0010 · Tile order | Only 2 of 18 response hashes matched both controls. Two runs of the same 4,096-token prompt repeated a numeric pattern in a filename. | Leave the override off. Investigate the changed outputs before comparing speed. |",
        "| 0012 · Padding | The grouped-query ratio is eight. It already fills the tile. | No padding to remove here. |",
        "| 0014 · Weight staging | Disabling staging reduced median decode speed at all three lengths against controls B and C. At 512 tokens, decode fell to 231.73 tokens/s from 243.79 and 241.24. | Keep staging enabled. |",
        "| 0015 · Matrix-matrix threshold | The SM 120 path uses the upstream threshold. | No change for this GPU. |",
        "| 0016 · Group by expert | Grouping reduced total throughput to 397.21 tokens/s at P4 and 493.12 at P8. Both controls exceeded 443 at P4 and 587 at P8. | Leave the override off. |",
        "| 0025 · Inclusive gate threshold | Both trials decoded more slowly than control B at all three lengths. The threshold made 165 of 330 traced gate launches eligible for 0024. | Leave the override off. |",
        "| 0024 · Split gate | With 0025 enabled, split improved decode against both inclusive trials at all three lengths. It still trailed control B at every length. | Keep the default gate path. |",
        "| 0026 · Matrix-vector geometry | At 512 tokens, forcing the layout reduced single-stream decode to 229.08 tokens/s from 239.81 and 242.74. It trailed both controls at 4K and 16K too. | Leave the override off. All 18 output hashes changed. |",
        "| 0096 · Lightning indexer | With four streams, the repeat measured 146.45 tokens/s per stream with the override off and 145.26 with it on. The isolated kernel result did not carry over. | Leave the override off. |",
        "| 0097 · Fused normalization | Across [three pairs](../data/extended/rtx5090/hc-pairs.csv) without observed swap, prefill changed by +1.87%, +1.48% and −0.67% at 4,096 tokens. At 16,384 it fell by 0.32% to 0.33% each time. | Leave the override off. |",
        "", "The [dispatch traces](../data/extended/rtx5090/launch-counts.csv) include graph capture and exclude graph replay.",
        "On Q8_0, all 84 traced fused gates kept the long-row path. The short-row split in 0024 did not activate.",
        "On APEX, the 0014 diagnostic changed all 3,229 observed matrix-vector launches from staged to unstaged.",
        "In the [0097 repeats](../harness/extended/rtx5090/README.md#patch-0097-repeats-on-apex), the first control used up to 1,280 MiB of swap during measurement.",
        "We kept pair 1 as a diagnostic. In pairs 2 to 4, all 18 response hashes matched and the server recorded no storage reads during measured requests.",
        "The 0097 diagnostic recorded 316 normalization quantization launches and 316 matching pre-kernel launches.",
        "Use the [measured comparisons](../data/extended/rtx5090/switch-comparison.csv),",
        "[ranges](../data/extended/rtx5090/switch-summary.csv), [four-stream repeats](../harness/extended/rtx5090/README.md#repeats)",
        "and [reproduction commands](../harness/extended/rtx5090/README.md#cuda-switches-on-apex) to check the timing results.",
        "Output differences alone cannot establish a kernel error.", "",
    ]


def exclusions(requests, name):
    """Describe every flagged primary response, independent of engine and mode."""
    flagged = [r for r in requests if r["rep"] and r["status"] == "degenerate"]
    if not flagged:
        return []
    lines = [
        "**Repetitive outputs.** These responses count as completed. The speed tables omit the entire affected scenario.",
        "The [output checks](../harness/extended/README.md#output-screening) detect some loops. They cannot establish accuracy.",
        "Request indices start at zero.", "",
        "| Device | Engine | Weights | Mode | Prompt | P | Burst | Request | Observation |",
        "|---|---|---|---|---:|---:|---:|---:|---|",
    ]
    for row in flagged:
        note = row.get("anomaly") or "Repetition detected"
        if row["engine"] == "basalt" and note == "115 consecutive occurrences of token 15":
            note = "115 consecutive zero digits"
            if row["device"] == "rtx5090":
                note += ", also seen in a [fresh process](../data/extended/native/rtx5090-basalt-repeat.jsonl)"
        if row["engine"] == "ollama" and row["device"] in ("gb10", "thor") and row["weights"] == APEX and row["prompt_tokens"] == 4096:
            note = "Repeated numeric pattern in a filename"
        lines.append(f'| {name(row["device"])} | {name(row["engine"])} | {row["weights"]} | {row["mode"]} | '
                     f'{row["prompt_tokens"]:,} | {row["concurrency"]} | {row["rep"]} | {row["request"]} | {note} |')
    return lines + [""]


def parity(requests, name):
    """Match the LocalAI API to stock completions for each full three-burst series."""
    groups = {}
    for row in requests:
        engine = row["engine"]
        if row["interface"] != "completions" or engine not in ("stock", "localai"):
            continue
        if not row["rep"] or row["status"] != "ok" or not row.get("output_sha256"):
            continue
        key = row["device"], row["weights"], row["mode"]
        cell = row["prompt_tokens"], row["concurrency"]
        case = groups.setdefault(key, {}).setdefault(cell, {})
        pair = row["rep"], row["request"]
        case.setdefault(engine, {})[pair] = row["output_sha256"]
    lines = []
    for (device, weights, mode), cells in sorted(groups.items()):
        results = []
        for n, p in ((512, 1), (4096, 1), (16384, 1), (512, 4), (512, 8)):
            case = cells.get((n, p), {})
            a, b = case.get("stock", {}), case.get("localai", {})
            required = {(r, i) for r in (1, 2, 3) for i in range(p)}
            if a.keys() == b.keys() == required:
                results.append(f"{sum(a[k] == b[k] for k in a)}/{len(a)}")
            else:
                results.append("—")
        if results != ["—"] * len(results):
            lines.append(f"| {name(device)} | {weights} | {mode} | " + " | ".join(results) + " |")
    if not lines:
        return []
    return [
        "**Output text can differ even with one stream.** Each entry counts identical SHA-256 hashes of the response text from stock llama.cpp and the LocalAI HTTP API.",
        "We pair the same prompts by burst and request index. A dash means the two servers lack a complete, valid pair of runs.",
        "Equal token counts allow timing comparisons. These checks do not measure answer quality.", "",
        "| Device | Weights | Mode | 512 · P1 | 4,096 · P1 | 16,384 · P1 | 512 · P4 | 512 · P8 |",
        "|---|---|---|---:|---:|---:|---:|---:|",
        *lines, "",
    ]
