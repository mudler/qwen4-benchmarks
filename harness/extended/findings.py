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
        result += ["See the [build and run commands](../harness/extended/rtx5090/README.md) and "
                   "[memory measurements](../data/extended/rtx5090/memory.csv).", ""]
    return result
