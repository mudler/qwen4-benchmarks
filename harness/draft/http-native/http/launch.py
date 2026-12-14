"""Start the LocalAI API or a private Ollama instance for one trial."""
from pathlib import Path
import json
import os
import platform
import subprocess
import urllib.request


def cpu_moe():
    layers = int(os.getenv("CPU_MOE", "9"))
    if not 0 <= layers <= 40:
        raise ValueError("CPU_MOE must be between 0 and 40")
    return layers


def prepare(engine, device, model, weights, mode, slots, port, folder):
    if engine == "ollama":
        home = Path("ollama-home").resolve()
        home.mkdir(exist_ok=True)
        env = dict(HOME=str(home), OLLAMA_MODELS=str(home / "models"),
                   OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_NUM_PARALLEL=str(slots),
                   OLLAMA_CONTEXT_LENGTH="32768", OLLAMA_FLASH_ATTENTION="1",
                   OLLAMA_KV_CACHE_TYPE="f16", OLLAMA_NO_CLOUD="1", OLLAMA_KEEP_ALIVE="-1",
                   OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_DEBUG="1", NO_PROXY="127.0.0.1,localhost")
        return [os.environ.get("OLLAMA_BIN", "ollama/bin/ollama"), "serve"], env
    root = folder.resolve() / "frontend"
    for d in ("home", "models", "data", "backends", "gen", "up", "config"):
        (root / d).mkdir(parents=True, exist_ok=True)
    file = Path(model)
    paths = file.parent.glob("*.gguf") if weights == "q8" else [file]
    for path in paths:
        (root / "models" / path.name).symlink_to(path.resolve())
    yaml = Path("qwen4.yaml").read_text().replace("parallel:1", f"parallel:{slots}")
    yaml = yaml.replace("v2.gguf", file.name)
    if device != "rtx5090":
        yaml = yaml.replace("  - override_tensor:per_layer_token_embd.weight=CPU\n", "")
    elif weights == "q8":
        yaml = yaml.replace("lazy_mode:off", "lazy_mode:auto") + f"  - n_cpu_moe:{cpu_moe()}\n"
    if mode == "off":
        yaml += "  - spec_mode:off\n"
    else:
        yaml = yaml.replace("spec_type:none", "spec_type:draft-mtp")
        yaml += "  - spec_n_max:3\n"
        if mode == "auto":
            yaml += "  - spec_mode:auto\n"
        else:
            yaml += ("  - spec_mode:fixed\n  - spec_max_streams:0\n"
                     "  - spec_p_min:0.0\n  - spec_vocab_trim:off\n")
    (root / "models/qwen4.yaml").write_text(yaml)
    libs = [Path("deps/root/usr/lib") / (platform.machine() + "-linux-gnu"), Path("build/bin")]
    env = dict(HOME=str(root / "home"), TMPDIR=str(root),
               LD_LIBRARY_PATH=":".join(str(p.resolve()) for p in libs) + ":" + os.getenv("LD_LIBRARY_PATH", ""),
               LLAMA_LOCALAI_NGRAM_AUTO="0", LLAMA_LOCALAI_MTP_LOOKUP="0")
    binary = os.getenv("LOCALAI_BIN", "./local-ai")
    backend = Path(os.getenv("GRPC_BIN", "gen/grpc-server")).resolve()
    cmd = [binary, "run", "--address", f"127.0.0.1:{port}",
           "--models-path", str(root / "models"), "--data-path", str(root / "data"),
           "--backends-path", str(root / "backends"), "--generated-content-path", str(root / "gen"),
           "--upload-path", str(root / "up"), "--localai-config-dir", str(root / "config"),
           "--external-grpc-backends", f"llama-cpp:{backend}", "--disable-web-ui", "--log-level", "debug"]
    return cmd, env


def preload(url, env, weights, model, enabled, folder):
    alias = "qwen4-" + weights
    cli = os.getenv("OLLAMA_BIN", "ollama/bin/ollama")
    child = {**os.environ, **env}
    modelfile = folder / "Modelfile"
    target = Path(model).resolve()
    if weights == "q8":
        target = Path(model).parent.resolve() / "Qwen4-35B-A3B-Q8_0-*-of-00002.gguf"
        if len(list(target.parent.glob(target.name))) != 2:
            raise ValueError("Both Q8_0 GGUF shards must be present")
    modelfile.write_text(f"FROM {target}\nPARAMETER num_ctx 32768\n"
                         "PARAMETER num_batch 2048\nPARAMETER temperature 0\nPARAMETER seed 1\n")
    if subprocess.run([cli, "show", alias], env=child, stdout=subprocess.DEVNULL).returncode:
        with (folder / "import.log").open("w") as log:
            subprocess.run([cli, "create", alias, "-f", str(modelfile)], check=True,
                           env=child, stdout=log, stderr=log)
    data = dict(model=alias, raw=True, stream=False, keep_alive=-1,
                options=dict(num_ctx=32768, num_batch=2048, draft_num_predict=3 if enabled else 0))
    req = urllib.request.Request(url + "/api/generate", json.dumps(data).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=int(os.getenv("OLLAMA_PRELOAD_TIMEOUT", "900"))) as response:
        result = json.load(response)
        if "error" in result:
            raise RuntimeError(result["error"])
        (folder / "preload.json").write_text(json.dumps(result))
