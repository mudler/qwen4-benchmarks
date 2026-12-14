"""Audit guarded HTTP trials. Only export timings, counters, settings and digests."""
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native"))
from check import anomaly

WEIGHTS = {"apex": "APEX-I-Balanced-v2", "q8": "Q8_0"}


def validate(folder, tokenizer):
    c = json.loads((folder / "config.json").read_text())
    engine, mode, p = c["engine"], c["mode"], c["slots"]
    trial = int(folder.name.split("-")[0])
    guard = json.loads((folder.parents[1] / (folder.name + "-guard.json")).read_text())
    assert guard["exit_status"] == guard["peak_other_gpu_processes"] == 0
    assert 0 <= guard["peak_other_cpu_cores"] < 1
    assert c["max_draft"] == (0 if mode == "off" else 3)
    log = (folder / "server.log").read_bytes()
    if engine == "stock":
        assert ("--spec-type" in c["command"]) == (mode == "mtp")
        assert f"n_slots = {p}, n_ctx_slot = 32768".encode() in log
    if engine == "localai":
        config = (folder / "frontend/models/qwen4.yaml").read_text()
        assert "context_size: 32768" in config and f"parallel:{p}" in config
        assert ("spec_type:draft-mtp" in config) == (mode != "off")
        assert f"n_slots = {p}, n_ctx_slot = 32768".encode() in log
        if mode == "mtp":
            assert "spec_mode:fixed" in config and "spec_max_streams:0" in config
            assert b"spec_mode: fixed, up to 3 tokens" in log
    if engine == "ollama":
        assert (b"--spec-type draft-mtp" in log) == (mode == "mtp")
    batches = list(map(json.loads, (folder / "results.jsonl").read_text().splitlines()))
    assert len(batches) == 4 * len(c["lengths"])
    for i, batch in enumerate(batches):
        n = c["lengths"][i // 4]
        assert batch["pp"] == n and batch["rep"] == i % 4
        values = batch["values"]
        assert len(values) == p
        wall = max(v["end"] for v in values) - min(v["start"] for v in values)
        part = log[batch["start"]:batch["stop"]].decode(errors="replace")
        counts = [(int(a), int(d)) for a, d in re.findall(
            r"draft acceptance = .*?\(\s*(\d+) accepted /\s*(\d+) generated\)", part)]
        prompts = [(float(ms), int(tokens)) for ms, tokens in re.findall(
            r"prompt eval time =\s*([0-9.]+) ms /\s*(\d+) tokens", part) if int(tokens) > 1]
        assert all(0 <= a <= d for a, d in counts) and len(counts) <= p
        if mode == "off":
            assert not counts
        if engine == "stock":
            direct = [(v["timings"].get("draft_n_accepted", 0), v["timings"].get("draft_n", 0))
                      for v in values]
            assert sorted(counts) == sorted((a,d) for a,d in direct if d)
        if engine == "localai":
            assert len(prompts) == p and len(set(k for ms,k in prompts)) == 1, (folder, i, prompts)
            outputs = [int(x) for x in re.findall(
                r"\|\s+eval time =\s*[0-9.]+ ms /\s*(\d+) tokens", part)]
            assert len(outputs) == p and len(set(outputs)) == 1, (folder, i, outputs)
        for k, v in enumerate(values):
            stamps, pieces = v["stamps"], v["pieces"]
            assert len(stamps) == len(pieces) and stamps == sorted(stamps)
            assert v["start"] <= stamps[0] <= stamps[-1] <= v["end"]
            text = "".join(pieces)
            ids = tokenizer.encode(text, add_special_tokens=False).ids
            u, t, f = v["usage"], v["timings"], v["final"]
            if engine == "stock":
                inp, generated = t["prompt_n"], t["predicted_n"]
                cache, ms = t["cache_n"], t["prompt_ms"]
                a, d = direct[k]
            else:
                a, d = (counts or [(0, 0)])[0] if p == 1 else (None, None)
                if engine == "ollama":
                    inp, generated = f["prompt_eval_count"], f["eval_count"]
                    cache = f.get("prompt_eval_cached_count")
                    ms = f["prompt_eval_duration"] / 1e6
                else:
                    inp, generated = prompts[0][1], outputs[0]
                    assert u.get("completion_tokens") in (None, 0, generated)
                    cache = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
                    ms = prompts[0][0] if p == 1 else None
            reason = anomaly(ids, text)
            status = "ok"
            if inp != n or cache:
                status = "mismatch"
            elif generated != 128:
                status = "short"
            elif reason:
                status = "degenerate"
            elif mode != "off" and (d == 0 or len(counts) != p):
                status = "inactive" if not counts or d == 0 else "partial"
            step = (stamps[-1] - stamps[0]) / (generated - 1) if generated > 1 else None
            row = dict(device=c["device"], trial=trial, engine=engine, weights=WEIGHTS[c["weights"]],
                       interface="generate" if engine == "ollama" else "completions", mode=mode,
                       context_tokens=32768, prompt_tokens=n, concurrency=p, rep=i % 4, request=k,
                       input_tokens=inp, output_tokens=generated, cached_tokens=cache,
                       output_sha256=hashlib.sha256(text.encode()).hexdigest(),
                       ttft_ms=1000 * (stamps[0] - v["start"]), wall_s=wall,
                       tpot_ms=1000 * step if step else None, decode_tps=1 / step if step else None,
                       prefill_tps=inp * 1000 / ms if ms and not cache else None,
                       drafted=d, accepted=a, status=status, pieces=len(pieces), retokenized=len(ids),
                       guard_cpu_peak=guard["peak_other_cpu_cores"], guard_gpu_peak=0)
            if c["device"] == "rtx5090" and c["weights"] == "q8":
                if engine == "stock":
                    cmd = c["command"]
                    row["cpu_moe_requested"] = int(cmd[cmd.index("-ncmoe") + 1])
                elif engine == "localai":
                    layers, = re.findall(r"n_cpu_moe:(\d+)", config)
                    row["cpu_moe_requested"] = int(layers)
            if reason:
                row["anomaly"] = reason
            if d is None and k == 0:
                if engine == "localai":
                    row["burst_prompt_ms"] = [duration for duration, _ in prompts]
                row.update(burst_accepted=sum(v[0] for v in counts), burst_drafted=sum(v[1] for v in counts),
                           burst_counters=len(counts))
            yield row


if __name__ == "__main__":
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(sys.argv[1])
    for name in sys.argv[2:]:
        for row in validate(Path(name), tokenizer):
            print(json.dumps(row))
