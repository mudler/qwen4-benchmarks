# Compare multi-token prediction over HTTP

This replay uses the stock llama.cpp completion API, the LocalAI completion API and Ollama raw generation. The [native replay](../native/README.md) uses token IDs instead.

## Prepare a fresh working directory

Follow the [prompt instructions](../../../extended/README.md) and verify the tokenizer and all 20 input files. Set H to the absolute path of this repository’s harness directory, P to the generated prompt directory, and LLAMA and LOCALAI to clones of the two source repositories. On Linux, install Bash, Python 3, CMake, GCC, Ninja, GNU patch, curl, zstd and CUDA 13. The LocalAI script uses apt and dpkg to unpack dependencies into the working directory.

Use architecture 120 for RTX 5090, 121 for GB10 and 110 for Thor. Keep each device’s runs in a separate directory. This example uses the RTX 5090.

```sh
set -euo pipefail
export DEVICE=rtx5090 ARCH=120
cp "$H"/draft/http-native/http/{*.sh,*.py,*.sha,*.sha256,*.yaml} .
cp "$H"/draft/http-native/native/guard.py .
cp "$P"/pp*.jsonl .
sha256sum -c workload.sha256
bash "$H"/draft/model.sh
bash q8.sh
git -C "$LOCALAI" archive d946572e06c800d37da341cef4dd672adf343543:backend/cpp/llama-cpp | gzip >localai.tar.gz
git -C "$LOCALAI" archive --format=tar.gz d946572e06c800d37da341cef4dd672adf343543 backend/cpp/llama-cpp backend/backend.proto >api-localai.tar.gz
git -C "$LLAMA" archive --format=tar.gz d6affb538d63b02a8d7166b8a0ff3a1add18d522 >llama.tar.gz
mkdir upstream
tar xf llama.tar.gz -C upstream
cmake -S upstream -B native -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES="$ARCH" \
  -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_SERVER=ON \
  -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF
ninja -C native -j10 llama-server
bash "$H"/extended/experts/build.sh
bash build-api.sh
bash fetch-ollama.sh
```

The [model script](../../model.sh) checks APEX I-Balanced v2. Both [Q8_0 shards](q8.sha) must stay together. The Ollama model file names both shards with a [wildcard](https://github.com/ollama/ollama/blob/v0.40.21/parser/parser.go#L190-L204). Its [split GGUF importer](https://github.com/ollama/ollama/blob/v0.40.21/server/create.go#L685-L701) reads both files. The gRPC backend links the clean patched libraries from build/bin. The API frontend is LocalAI v5.2.0. The Ollama release is v0.40.21. Both downloads include SHA-256 checks.

## Replay

Each invocation takes an engine, weight label, trial number, slot counts and modes. The full command below includes cases that can exceed available memory. To repeat a subset, pass only those combinations. Use a fresh directory for each retry. Leave raw logs, prompts, model caches and application home directories out of version control.

```sh
for weights in apex q8; do
  for engine in stock localai ollama; do
    bash suite.sh "$engine" "$weights" 1 '1 4 8' 'off mtp'
  done
done
python3 "$H"/draft/http-native/http/check_http.py "$P"/../tokenizer.json runs/* >http.jsonl
```

The process guard rejects any competing GPU process or a sampled load of at least one other CPU core. The first request or burst at each length warms the server. Ollama starts separately for each length at one stream because the long prompts share prefixes. The other servers start once per concurrency level and mode. The client records the first and last nonempty response fragments, terminal times and log offsets for each burst.

### Draft settings

- Stock llama.cpp uses `--spec-type draft-mtp --spec-draft-n-max 3`. The control omits these flags.
- LocalAI requests `spec_type:draft-mtp` and `spec_mode:fixed`. It sets the cap to three, the probability threshold to zero and `spec_max_streams:0` to keep drafting available at higher concurrency. Automatic n-gram drafting, MTP lookup and vocabulary trimming are off. The control uses `spec_type:none` and `spec_mode:off`. See [the options](https://github.com/mudler/LocalAI/blob/d946572e06c800d37da341cef4dd672adf343543/backend/cpp/llama-cpp/grpc-server.cpp).
- Ollama passes `draft_num_predict` as three or zero for both loading and generation. Its [launcher](https://github.com/ollama/ollama/blob/v0.40.21/llm/llama_server.go#L888-L931) selects the embedded MTP head and enables backend draft sampling when active.

Stock counts come from the streamed response and must agree with the log. LocalAI and Ollama use the server log for the same burst. LocalAI can return zero in the streamed usage fields. Its logged prompt and generation counts must be uniform within each burst. Nonempty response fragments can contain multiple tokens. For concurrent LocalAI runs, the checker saves all prompt times on request zero to calculate median prefill for the burst. A concurrent log does not identify which client submitted each request. Request zero carries the burst totals in these cases. The checker leaves unavailable per-request counters empty. A request without evidence of proposals cannot establish active drafting.


## Check memory placement and guest CPU time

Run `python3 placement.py runs/* >placement.csv` in the HTTP working directory. The script reads GPU layer counts and model buffer sizes from the server log. Empty fields mean the server omitted these startup lines. The CPU-mapped count is the number of reported buffers. It does not count layers or measure PCIe transfers.

The guard samples the aggregate Linux CPU line from `/proc/stat`. The script divides the increase in steal ticks by the increase in the first eight counters, from the first to last sample of each process. This includes model loading, warmup and generation. It does not isolate a particular request.
