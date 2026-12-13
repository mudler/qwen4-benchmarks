import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from quality import anomaly

for path in map(pathlib.Path, sys.argv[1:]):
    cfg = json.loads((path / "config.json").read_text())["options"]
    for line in (path / "results.jsonl").read_text().splitlines():
        r = json.loads(line)
        wall = max(v["end"] for v in r["values"]) - min(v["start"] for v in r["values"])
        for i, v in enumerate(r["values"]):
            loop = anomaly(v["sample"], [])
            t = v["timings"]
            n = v["usage"].get("prompt_tokens", t.get("prompt_n"))
            print(
                json.dumps(
                    {
                        "device": "rtx5090",
                        "engine": "localai"
                        if cfg["arm"] == "localai"
                        else "stock"
                        if cfg["arm"].startswith("stock")
                        else "localai-patched-llama.cpp",
                        "weights": "APEX-I-Balanced-v2"
                        if cfg["model"] == "v2.gguf"
                        else "Q8_0",
                        "mode": "lazy-ple-pilot"
                        if cfg.get("pilot")
                        else {
                            "stock": "ple-ram",
                            "patched": "ple-ram",
                            "localai": "ple-ram"
                            if cfg["model"] == "v2.gguf"
                            else "experts-ram",
                            "stream": "stream"
                            if cfg["device"] == 16384
                            else f"stream{cfg['device'] // 1024}",
                            "stockram": "experts-ram",
                            "ram": "experts-ram7" if cfg.get("cpu") == 7 else "experts-ram",
                        }.get(cfg["arm"], cfg["arm"]),
                        "interface": "completions",
                        "prompt_tokens": r["pp"],
                        "concurrency": r["slots"],
                        "rep": r["rep"],
                        "request": i,
                        **({"anomaly": loop} if loop else {}),
                        "status": "degenerate"
                        if loop
                        else "mismatch"
                        if n != r["pp"]
                        else ("short" if v["n"] < 128 else "ok"),
                        "input_tokens": n,
                        "cached_tokens": t.get("cache_n"),
                        "output_sha256": v["sha"],
                        "output_tokens": v["n"],
                        "ttft_ms": 1000 * v["ttft"],
                        "tpot_ms": 1000 * v["tpot"],
                        "decode_tps": 1 / v["tpot"],
                        "prefill_tps": t.get("prompt_per_second"),
                        "wall_s": wall,
                    }
                )
            )
