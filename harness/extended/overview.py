"""Show the same workloads in a fixed engine order, without pooling configurations."""
from findings import APEX, slug

DEVICES = {"rtx5090": "RTX 5090", "gb10": "GB10", "thor": "Thor"}
INTERFACES = {"stock": "completions", "localai": "completions", "ollama": "generate",
              "strata": "native", "polystrata": "native", "basalt": "native"}
PACKS = {"strata": "Balanced+PLE-Q8_0", "basalt": "NVFP4"}
Q8 = "Q8_0"
NV = "NVFP4-GGUF"
LEGACY = "rtx5090-q8-0-experts-ram-completions"
PROMPTS = (512, 4096, 16384)
METRICS = ("prefill_tps", "decode_tps", "ttft_ms")


def detail_anchor(*key):
    section = slug(*key)
    return section + "-details" if section == LEGACY else section


def families(groups):
    return (APEX, Q8, NV) if any(k[1] == NV for k in groups) else (APEX, Q8)


def baseline(groups, device, weights):
    for engine, interface in INTERFACES.items():
        pack = PACKS.get(engine, weights) if weights == APEX else weights
        if weights == NV and engine == "basalt":
            pack = PACKS["basalt"]
        mode = "off"
        if device == "rtx5090" and interface == "completions":
            mode = "experts-ram" if weights == Q8 else "ple-ram"
        key = device, pack, mode, interface
        cells = {(r["prompt_tokens"], r["concurrency"]): r
                 for r in groups.get(key, []) if r["engine"] == engine}
        yield engine, key, cells


def metric(row, field, fmt):
    if row is None:
        return "—"
    if row["valid_reps"] != row["reps"] or row["reps"] < 3:
        return "excluded"
    return fmt(row[field]) if row[field] is not None else "n/a"


def table(series, name, fmt, report, invalid):
    lines = ["| Engine | Model and API | One stream | 512 | 4,096 | 16,384 | 4 streams<br>tok/s | 8 streams<br>tok/s |",
             "|---|---|---|---:|---:|---:|---:|---:|"]
    for engine, key, cells in series:
        label = "Stock llama.cpp" if engine == "stock" else name(engine)
        if cells:
            section = detail_anchor(*key)
            label = f"[{label}]({report}#{section})"
        model = {APEX: "APEX", PACKS["strata"]: "Balanced", PACKS["basalt"]: "NVFP4 pack"}.get(key[1], key[1])
        units = "Prefill&nbsp;(tok/s)<br>Decode&nbsp;(tok/s)<br>TTFT&nbsp;(ms)"
        fields = [label, f"{model}<br>{key[3]}" if cells else "—", units if cells else "—"]
        for n in PROMPTS:
            if (n, 1) not in cells and (*key, engine, n, 1) in invalid:
                fields.append("excluded")
                continue
            values = [metric(cells.get((n, 1)), field, fmt) for field in METRICS]
            fields.append(values[0] if values[0] in ("—", "excluded") else "<br>".join(values))
        for p in (4, 8):
            if (512, p) not in cells and (*key, engine, 512, p) in invalid:
                fields.append("excluded")
            else:
                fields.append(metric(cells.get((512, p)), "throughput_tps", fmt))
        lines.append("| " + " | ".join(fields) + " |")
    return lines + [""]


def overview(groups, name, fmt, report="", invalid=(), paged=False):
    lines = [" · ".join(f"[**{device}**](#{device.lower().replace(' ', '-')})"
                        for device in DEVICES.values())
             + (f" · [**35-cell paged serving**]({report.replace('extended.md', 'paged.md') or 'paged.md'})" if paged else "")
             + f" · [**Where Basalt gained time**]({report.replace('extended.md', 'basalt.md') or 'basalt.md'})"
             + f" · [**CUDA patch decisions**]({report}#cuda-patch-decisions)"
             + f" · [Comparison limits]({report}#limits-on-comparisons)"
             + f" · [Technical appendix]({report}#technical-appendix)", "",
             "Each stream requests 128 output tokens. The tables show medians across three bursts after warmup.",
             "Compare runs with the same weights, interface and memory placement. Native engines receive token IDs directly.",
             "HTTP requests include text processing. Different settings and output text limit comparisons.", "",
             "**One stream** uses 512, 4,096 or 16,384 prompt tokens. Prefill and decode use tokens/s. "
             "TTFT is the wait for the first token in ms.",
             "**Four and eight streams** show total output tokens/s, including prefill, with 512 prompt tokens per stream.", "",
             "A dash means no measurement. **excluded** means the scenario failed the work or output checks. "
             "**n/a** means a metric was unavailable. Select an engine for request counts and charts.", "",
             "APEX means I-Balanced v2 GGUF. Strata uses its Balanced pack with a Q8_0 embedding table. "
             "Basalt uses NVFP4. Neither pack counts as a Q8_0 model. "
             f"[Routed expert precision and embedding formats]({report.replace('extended.md', 'quantization.md') or 'quantization.md'})", ""]
    for device, title in DEVICES.items():
        lines += [f"## {title}", ""]
        if device == "gb10":
            lines += ["The CPU and GPU share 128 GB of memory.", ""]
        if device == "thor":
            lines += ["Strata reads its embedding table from disk. The Basalt release does not support Thor.", ""]
            lines += ["LocalAI and stock llama.cpp often returned different text even with one stream.",
                      f"Check the [response hashes]({report}#limits-on-comparisons) before interpreting speed differences.", ""]
        for weights in families(groups):
            if device == "rtx5090" and weights == Q8:
                lines += [f'<a name="{LEGACY}"></a>', ""]
            family = "APEX and native packs" if weights == APEX else weights
            lines += [f"### {title} {family}", ""]
            if weights == NV:
                lines += ["This GGUF mixes NVFP4 gate and up tensors with Q5_K down tensors and an IQ4_NL embedding table.",
                          "Where available, the Basalt row repeats the separate native pack from the first table.", ""]
                if device == "rtx5090":
                    prefix = "../" if not report else ""
                    lines += [f"[Why Basalt and LocalAI differ on long prompts and at eight streams]({prefix}reports/basalt.md)", "",
                              "Stock llama.cpp and LocalAI keep the embedding table in host memory. Ollama reads it on demand.",
                              "PolyStrata prefill ranged from 2,144 to 7,805 tokens/s at 512 tokens with one stream.",
                              "Stock and patched llama.cpp both selected FP4 matrix multiplication during prefill. "
                              "After the first token, the single-stream traces showed matrix-vector kernels with Q8_1 activations.",
                              f"See the [model layout and launch commands]({prefix}harness/extended/rtx5090/nvfp4/README.md).", ""]
            elif device == "rtx5090":
                if weights == APEX:
                    lines += ["Stock llama.cpp and LocalAI keep the per-layer embedding table (PLE) in host RAM and all experts on the GPU.",
                              "Ollama reads the PLE on demand. Strata reads it from disk. Basalt requests RAM. "
                              "PolyStrata maps the file and its 512-token prefill varied across runs.", ""]
                else:
                    lines += ["Stock llama.cpp and LocalAI run nine expert layers on the CPU and read the PLE on demand.",
                              "CPU contention differed across runs. Ollama read from storage. PolyStrata cached some experts on the GPU.",
                              f"See the [placement tests]({report}#rtx-5090-memory-placement-with-q8_0) before comparing speeds.", ""]
            if device == "gb10" and weights == NV:
                article = report.replace("extended.md", "basalt.md") or "basalt.md"
                lines += [f"[How the Basalt comparison changes on GB10]({article}#how-much-changes-on-gb10)", ""]
            if device == "gb10" and weights == APEX:
                lines += ["PolyStrata expanded its expert cache from 75 to 5,497 entries during the one-stream series.",
                          "The prompt lengths therefore reflect different cache conditions. Both concurrent runs held all 10,240 experts.", ""]
            if device == "gb10" and weights == Q8:
                lines += ["PolyStrata expanded its expert cache from 3,143 to 5,765 entries during the one-stream series.",
                          "All three prompt lengths include this startup period. The P4 and P8 servers held all 10,240 experts.", ""]
            if device == "thor" and weights == Q8:
                lines += ["PolyStrata filled its expert cache during the 512-token test. TTFT includes that work.", ""]
            series = list(baseline(groups, device, weights))
            lines += table(series, name, fmt, report, invalid)
            links = []
            if any(cells.get((512, 1), {}).get("decode_tps") for _, key, cells in series
                   if weights != NV or key[1] == NV):
                prefix = "../" if not report else ""
                links.append(f"[{title} {family} · 512-token chart]({prefix}charts/extended/{slug(device, weights)}-overview.svg)")
            if device == "rtx5090" and weights != NV:
                links.append(f"[Patched standalone llama.cpp and other placements]({report}#rtx-5090-memory-placement-with-{weights.lower()})")
            if links:
                lines += [" · ".join(links), ""]
    return lines
