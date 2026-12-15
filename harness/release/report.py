"""Render a release comparison using only public measurement fields."""

NAMES = {"apex": "APEX I-Balanced", "q8": "Q8_0"}


def revision(repo, sha):
    return f"[{sha[:8]}](https://github.com/{repo}/commit/{sha})"


def change(a, b, key):
    before, after = a[key], b[key]
    if before is None or after is None:
        return "—"
    return f"{before:,.2f} → {after:,.2f} ({100 * (after / before - 1):+.1f}%)"


def prompt_label(row):
    size = f"{row['prompt']:,}"
    if row["cached_input_tokens"]:
        size += f" ({row['cached_input_tokens']:,} cached)"
    return size


def pair_rows(rows):
    by_key = {}
    for row in rows:
        key = (row["device"], row["model"], row["slots"], row["prompt"])
        by_key.setdefault(key, {})[row["arm"]] = row
    for key, arms in by_key.items():
        yield key, arms["release"], arms["master"]


def render(data, summary):
    release = revision("mudler/LocalAI", data["release_sha"])
    master = revision("mudler/LocalAI", data["master_sha"])
    old_pin = revision("ggml-org/llama.cpp", data["release_pin"])
    new_pin = revision("ggml-org/llama.cpp", data["master_pin"])
    lines = [
        f"# LocalAI {data['release']} and master on Qwen4",
        "",
        (
            f"We compared LocalAI {data['release']} ({release}, llama.cpp {old_pin}) "
            f"with master ({master}, llama.cpp {new_pin}). Each side ran its own API frontend and matching "
            "backend. Both used the same weight files, prompts and [model settings](../harness/release/qwen4.yaml). "
            "Defaults such as speculative decoding and memory placement can change between versions."
        ),
        "",
        (
            "Each cell reads **release → master**. Changes compare medians of the same matched warm bursts. "
            "Higher token rates are better. Lower times to first text are better. At one stream the overall "
            "rate includes the time to read the prompt. With multiple streams it counts all output tokens "
            "over the wall time of the burst."
        ),
        "",
    ]
    pairs = list(pair_rows(summary["rows"]))
    for device in dict.fromkeys(k[0] for k, _, _ in pairs):
        rows = [r for r in summary["rows"] if r["device"] == device and r["warm_n"]]
        dates = sorted({r["date"] for r in summary["rows"] if r["device"] == device})
        notes = [f"Measured on {', '.join(dates)}."]
        if rows and all(r["mtp_observed"] for r in rows):
            notes.append("Both backends initialized multi-token prediction automatically.")
            if all(r["draft_limit"] == [6] for r in rows):
                notes.append("The configured draft limit was six tokens.")
        changed = [
            str(slots)
            for (gpu, model, slots, _), a, b in pairs
            if gpu == device
            and model == "apex"
            and a["draft_paused"]
            and slots in b["draft_active"]
        ]
        if changed:
            counts = " and ".join(changed)
            notes.append(
                f"In APEX runs with {counts} streams, the release logged a pause in drafting. "
                "Master logged adaptive drafting at full concurrency."
            )
        long_runs = [
            r
            for r in data["launches"]
            if r["device"] == device
            and r["arm"] == "master"
            and r["sequence"] == "standalone"
            and not r["errors"]
        ]
        if any(r["plain_selected"] and r["draft_resumed"] for r in long_runs):
            notes.append(
                "In at least one fresh 16,384-token launch, master selected plain decoding "
                "and later resumed drafting."
            )
        lines.extend(
            [
                f"## {device}",
                "",
                " ".join(notes),
                "",
                "| Weights | Streams | Input tokens each | Warm bursts each | Overall tokens/s | Decode tokens/s per stream | First text in ms |",
                "| --- | ---: | ---: | ---: | --- | --- | --- |",
            ]
        )
        for (gpu, model, slots, prompt), a, b in pairs:
            if gpu != device:
                continue
            lines.append(
                f"| {NAMES[model]} | {slots} | {prompt_label(a)} | {a['warm_n']} | "
                f"{change(a, b, 'aggregate_tps')} | {change(a, b, 'decode_tps')} | "
                f"{change(a, b, 'ttft_ms')} |"
            )
        lines.extend(
            [
                "",
                "| Weights | Streams | Input tokens each | Prefill tokens/s | Initial first text in ms | Matching warm responses |",
                "| --- | ---: | ---: | --- | --- | ---: |",
            ]
        )
        for (gpu, model, slots, prompt), a, b in pairs:
            if gpu != device:
                continue
            matched = f"{a['warm_text_matches']}/{a['warm_text_pairs']}" if a["warm_n"] else "—"
            lines.append(
                f"| {NAMES[model]} | {slots} | {prompt_label(a)} | {change(a, b, 'prefill_tps')} | "
                f"{change(a, b, 'cold_ttft_ms')} | {matched} |"
            )
        lines.append("")
    if summary["checkpoint_rows"]:
        lines.extend(
            [
                "## Separate check after 4,096-token requests",
                "",
                (
                    "In the original sequence, the 16,384-token prompts shared a long prefix with the preceding "
                    "4,096-token set. Both backends restored a 2,048-token checkpoint despite the request to disable "
                    "prompt caching. The rates below count the 14,336 newly evaluated tokens. A separate test uses "
                    "fresh processes to measure full prompts."
                ),
                "",
                "| Device | Input tokens | Newly evaluated | Warm bursts each | Prefill tokens/s | First text in ms |",
                "| --- | ---: | ---: | ---: | --- | --- |",
            ]
        )
        for (device, model, slots, prompt), a, b in pair_rows(summary["checkpoint_rows"]):
            evaluated = a["evaluated_input_tokens"]
            count = f"{evaluated:,}" if evaluated else "—"
            lines.append(
                f"| {device} | {prompt_label(a)} | {count} | {a['warm_n']} | "
                f"{change(a, b, 'prefill_tps')} | {change(a, b, 'ttft_ms')} |"
            )
        lines.append("")
        for (device, model, slots, prompt), a, b in pair_rows(summary["checkpoint_rows"]):
            matches = []
            for arm in ("release", "master"):
                hashes = {
                    (r["sequence"], r["pair"], v["rep"]): v["hashes"]
                    for r in data["launches"]
                    if not r["errors"]
                    and r["device"] == device
                    and r["prompt"] == prompt
                    and r["arm"] == arm
                    and r["model"] == model
                    for v in r["values"]
                    if v["rep"]
                }
                comparable = [
                    (value, hashes["standalone", p, i])
                    for (seq, p, i), value in hashes.items()
                    if seq == "after_4096" and ("standalone", p, i) in hashes
                ]
                if comparable:
                    matches.append(
                        f"{sum(x == y for x, y in comparable)}/{len(comparable)} on {arm}"
                    )
            if matches:
                lines.append(
                    f"On {device}, warm text matched between the two prompt sequences "
                    + " and ".join(matches)
                    + "."
                )
                lines.append("")
    failures = [r for r in data["launches"] if r["errors"]]
    reads = sum(
        1
        for r in data["launches"]
        if not r["errors"]
        for v in r["values"]
        if v["rep"] and v["read_bytes"]
    )
    swap = sum(1 for r in data["launches"] if not r["errors"] and r["peak_swap_kib"])
    checks = (
        "All launches passed the process and length checks. During warm bursts the monitor recorded "
        "no server disk reads. It detected no server swap."
        if not (failures or reads or swap)
        else f"The collector flagged {len(failures)} launch and prompt combinations. Among valid records, "
        f"{reads} warm bursts showed server disk reads and {swap} launch and prompt combinations "
        "showed sampled server swap. These measurements stay in the comparison."
    )
    lines.extend(
        [
            "## Reading the comparison",
            "",
            (
                "A full row has two independent launch pairs with the order reversed and three warm bursts per launch. "
                "Three bursts indicate a single matched pair. A dash means no estimate. The initial 512-token burst "
                "includes model loading after API readiness. It excludes process startup and can benefit from the "
                "file cache. Only the 512-token rows report initial latency. The first burst at each other length is a warmup."
            ),
            "",
            (
                "Each stream requested 128 tokens. We verified input and output lengths using backend counters. "
                "Matching responses count identical streamed text for the same input index and repetition. "
                "Slot scheduling and model defaults can change text even at temperature zero. This check does not score answer quality."
            ),
            "",
            (
                checks + " "
                "The sample is small, so a change of a few percent can reflect run variation."
            ),
            "",
            (
                "[Model revisions and summary](../data/release/summary.json) · "
                "[Measurements](../data/release/measurements.json) · "
                "[Method and replay](../harness/release/README.md)"
            ),
            "",
        ]
    )
    return "\n".join(lines)
