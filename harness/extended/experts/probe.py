"""Check whether the gather branch is entered by a single-token decode stream."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.request

port = 19397
server = f"http://127.0.0.1:{port}"
command = ["build/bin/llama-server", "-m", "v2.gguf", "-ngl", "99", "-np", "1",
           "-c", "32768", "-fa", "on", "-b", "2048", "-ub", "2048",
           "-kvu", "-ctk", "f16", "-ctv", "f16", "--fit", "off", "--no-repack",
           "-ot", "per_layer_token_embd.weight=CPU", "--no-ui", "--port", str(port),
           "-lm", "none", "-lzm", "off", "-lv", "4", "--no-warmup"]
log = Path("probe.log")
env = {**os.environ, "LD_PRELOAD":"./trace.so", "GGML_CUDA_DISABLE_GRAPHS":"1"}
assert env["LLAMA_LOCALAI_FP4_GATHER"] == "1"
data = []
with log.open("w") as stream:
    proc = subprocess.Popen(command, env=env, stdout=stream, stderr=stream)
    try:
        for _ in range(500):
            if proc.poll() is not None:
                raise RuntimeError("Probe failed to start")
            try:
                with urllib.request.urlopen(server+"/health",timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.5)
        else:
            raise TimeoutError("Probe did not become ready")
        # No model warmup. The large positive control comes last because the
        # gather implementation logs its first dispatch once per process.
        marker = b"LocalAI FP4 gather enabled"
        assert marker not in log.read_bytes()
        for length,prompt in ((1,[42]),(4096,json.loads(Path("pp4096-p1-r1.jsonl").read_text())["prompt"])):
            start = log.stat().st_size
            body = json.dumps(dict(prompt=prompt,n_predict=128,temperature=0,seed=1,
                                   cache_prompt=False,ignore_eos=True,stream=False)).encode()
            request = urllib.request.Request(server+"/completion",body,{"Content-Type":"application/json"})
            with urllib.request.urlopen(request,timeout=240) as response:
                result = json.load(response)
            trace = log.read_bytes()[start:]
            t = result["timings"]
            launches = trace.count(b"TRACE _Z18quantize_mmq_nvfp4IfLb1E")
            data.append(dict(prompt_tokens=t["prompt_n"], cache=t["cache_n"], generated=t["predicted_n"],
                             marker_count=trace.count(marker), fp4_scatter_launches=launches,
                             output_sha256=hashlib.sha256(result["content"].encode()).hexdigest()))
            print(data[-1],flush=True)
            assert t["prompt_n"] == length and t["cache_n"] == 0 and t["predicted_n"] == 128
            assert (marker in trace) == (length > 1)
            assert (launches > 0) == (length > 1)
    finally:
        proc.terminate()
        proc.wait(timeout=90)
Path("probe.json").write_text(json.dumps(data,indent=2)+"\n")
