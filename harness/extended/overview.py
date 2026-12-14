"""Show the same workloads in a fixed engine order, without pooling configurations."""
import csv
from statistics import median

from findings import APEX, slug
from drafting import compact

DEVICES = {"rtx5090": "RTX 5090", "gb10": "GB10", "thor": "Thor"}
INTERFACES = {"stock": "completions", "localai": "completions", "ollama": "generate",
              "strata": "native", "polystrata": "native", "basalt": "native"}
PACKS = {"strata": "Balanced+PLE-Q8_0", "basalt": "NVFP4"}
Q8 = "Q8_0"
NV = "NVFP4-GGUF"
LEGACY = "rtx5090-q8-0-experts-ram-completions"
PROMPTS = (512, 4096, 16384)
METRICS = ("decode_tps", "prefill_tps", "ttft_ms")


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
    lines = ["| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |",
             "|---|---|---|---|---|---:|---:|---:|---:|---:|"]
    for engine, key, cells in series:
        label = "Stock llama.cpp" if engine == "stock" else name(engine)
        if cells:
            section = detail_anchor(*key)
            label = f"[{label}]({report}#{section})"
        model = {APEX: "APEX", PACKS["strata"]: "Balanced", PACKS["basalt"]: "NVFP4 pack"}.get(key[1], key[1])
        units = "<b>Decode</b><br>Prefill<br>TTFT"
        layout = {"completions": "shared", "generate": "per slot", "native": "max"}[key[3]]
        if engine == "basalt":
            layout = "per slot"
        fields = [label, f"{model}<br>{key[3]}" if cells else "—",
                  "Off" if cells else "—", f"32,768<br>{layout}" if cells else "—",
                  units if cells else "—"]
        for n in PROMPTS:
            if (n, 1) not in cells and (*key, engine, n, 1) in invalid:
                fields.append("excluded")
                continue
            values = [metric(cells.get((n, 1)), field, fmt) for field in METRICS]
            fields.append(values[0] if values[0] in ("—", "excluded") else f"<b>{values[0]}</b><br>{values[1]}<br>{values[2]}")
        for p in (4, 8):
            if (512, p) not in cells and (*key, engine, 512, p) in invalid:
                fields.append("excluded")
            else:
                fields.append(metric(cells.get((512, p)), "throughput_tps", fmt))
        lines.append("| " + " | ".join(fields) + " |")
    return lines + [""]


def gb10_drafting(path, prefix):
    """Keep the separate server-timed experiment out of the replay medians."""
    with path.open(newline="") as src:
        samples = list(csv.DictReader(src))
    lines = ["### GB10 single-stream decode with and without drafting", "",
             "A separate test used patched llama-server with APEX, one slot and a **16,384-token context**.",
             "The server reported decode tokens/s for three runs per prompt and mode. The table shows medians.",
             "Only the edit returned identical text across modes. The run records omit exact prompt lengths.", "",
             "| Prompt | Output tokens | No drafting | MTP (auto) | DFlash2 (auto) |",
             "|---|---:|---:|---:|---:|"]
    for cell in ("prose", "code", "edit"):
        rates = []
        outputs = set()
        for arm in ("plain", "mtp", "auto"):
            runs = [r for r in samples if r["streams"] == "1" and r["cell"] == cell and r["arm"] == arm]
            if sorted(r["rep"] for r in runs) != ["0", "1", "2"]:
                raise ValueError(f"Expected three single-stream runs for {cell} {arm}")
            outputs.update(r["output_tokens"] for r in runs)
            rates.append(f'{median(float(r["tok_per_s"]) for r in runs):.1f}')
        if len(outputs) != 1:
            raise ValueError(f"Unequal output counts for {cell}")
        lines.append(f"| {cell.title()} | {outputs.pop()} | " + " | ".join(rates) + " |")
    return lines + ["", f"[Prompts, draft limits and ranges]({prefix}reports/dflash2-drafting.md) · "
                    f"[Individual runs]({prefix}data/dflash2-drafting/runs.csv)", ""]


def rtx_drafting(samples, prefix):
    """Show only measurements from the matched single-stream replay."""
    pairs = {}
    for row in samples:
        key = row["engine"], int(row["prompt_tokens"])
        mode = row["mode"]
        pair = pairs.setdefault(key, {})
        if mode not in ("off", "mtp") or mode in pair or int(row["context_tokens"]) != 32768:
            raise ValueError(f"Unexpected draft configuration for {key} {mode}")
        pair[mode] = row

    lines = ["### RTX 5090 single-stream decode with and without drafting", "",
             "This separate APEX test uses one slot, a **32,768-token context** and 128 output tokens.",
             "MTP uses the model’s multi-token prediction head. Each rate is the median of three prompts repeated across three trials.",
             "On each server, only 3 of 27 outputs matched the same prompt and trial without MTP. Different text can affect decode speed.",
             "The patched server runs llama.cpp with LocalAI patches directly, without the LocalAI API.", "",
             "| Server | Prompt tokens | No drafting (tok/s) | MTP (tok/s) | Accepted / proposed | Text matches |",
             "|---|---:|---:|---:|---:|---:|"]
    names = {"stock": "Stock llama.cpp", "patched": "Patched llama.cpp"}
    for (engine, prompt), pair in sorted(pairs.items()):
        rates = []
        counts = matches = "—"
        for mode in ("off", "mtp"):
            row = pair.get(mode)
            if not row:
                rates.append("—")
            elif int(row["reps"]) != 9 or row["valid_reps"] != row["reps"]:
                rates.append("excluded")
            else:
                rates.append(f'{float(row["decode_tps"]):,.3f}')
                if mode == "mtp" and row["drafted"] and row["accepted"]:
                    counts = f'{int(row["accepted"]):,} / {int(row["drafted"]):,}'
                if mode == "mtp" and rates[0] not in ("—", "excluded"):
                    matches = f'{int(row["matches_off"])} / 9'
        lines.append(f"| {names[engine]} | {prompt:,} | {rates[0]} | {rates[1]} | {counts} | {matches} |")
    return lines + ["", f"[Server settings and output checks]({prefix}harness/draft/README.md) · "
                    f"[Measurements]({prefix}data/draft/summary.csv)", ""]


def overview(groups, name, fmt, report="", invalid=(), paged=False, draft_path=None, rtx_path=None, paired=()):
    comparison = report.replace("extended.md", "drafting.md") or "drafting.md"
    has_rtx = rtx_path is not None and rtx_path.is_file()
    has_draft = draft_path is not None and draft_path.is_file()
    lines = [" · ".join(f"[**{device}**](#{device.lower().replace(' ', '-')})"
                        for device in DEVICES.values())
             + (f" · [**Drafting across engines**]({comparison})" if paired else "")
             + (" · [**RTX 5090 drafting**](#rtx-5090-single-stream-decode-with-and-without-drafting)" if has_rtx else "")
             + (" · [**GB10 drafting**](#gb10-single-stream-decode-with-and-without-drafting)" if has_draft else "")
             + (f" · [**35-cell paged serving**]({report.replace('extended.md', 'paged.md') or 'paged.md'})" if paged else "")
             + f" · [**Where Basalt gained time**]({report.replace('extended.md', 'basalt.md') or 'basalt.md'})"
             + f" · [**CUDA patch decisions**]({report}#cuda-patch-decisions)"
             + f" · [Comparison limits]({report}#limits-on-comparisons)"
             + f" · [Technical appendix]({report}#technical-appendix)", "",
             "**Single-stream decode** appears in bold. It measures tokens/s after the first token.",
             "The 512, 4,096 and 16,384 columns give prompt lengths in tokens. Prefill uses tokens/s. TTFT measures time to first token in milliseconds.", "",
             "Each stream requests 128 output tokens. The drafting tables pair MTP with an off control.",
             "Original Basalt results were measured with drafting disabled.",
             "The tables show medians across three bursts after warmup.",
             "Context shows the configured limit in tokens. Stock llama.cpp and LocalAI share one pool across slots.",
             "Ollama and Basalt set the limit per slot. Strata and PolyStrata report a maximum without specifying how streams share it.", "",
             "Compare runs with the same weights, interface and memory placement. Native engines receive token IDs directly.",
             "HTTP requests include text processing. Different settings and output text limit comparisons.", "",
             "**Four and eight streams** show total output tokens/s, including prefill, with 512 prompt tokens per stream.", "",
             "A dash means no measurement. **excluded** means the scenario failed the work or output checks. "
             "**n/a** means a metric was unavailable. Select an engine for request counts and charts.", "",
             "APEX means I-Balanced v2 GGUF. Strata uses its Balanced pack with a Q8_0 embedding table. "
             "Basalt uses NVFP4. The Strata and Basalt serving commands used here require native model packs and cannot load the full Q8_0 GGUF. "
             f"[Routed expert precision and embedding formats]({report.replace('extended.md', 'quantization.md') or 'quantization.md'})", ""]
    for device, title in DEVICES.items():
        lines += [f"## {title}", ""]
        lines += compact(paired, device, comparison)
        if device == "rtx5090" and has_rtx:
            with rtx_path.open(newline="") as src:
                lines += rtx_drafting(csv.DictReader(src), "" if report else "../")
        if device == "gb10":
            lines += ["The CPU and GPU share 128 GB of memory.", ""]
            if has_draft:
                lines += gb10_drafting(draft_path, "" if report else "../")
            if paged:
                article = report.replace("extended.md", "paged.md") or "paged.md"
                lines += [f"The separate paged tests cover [no drafting]({article}#gb10-without-drafting) "
                          f"and [MTP]({article}#gb10-with-built-in-multi-token-prediction) with one run per case.", ""]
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
