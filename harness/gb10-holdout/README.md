# Replay the GB10 direct packing holdout

Use the [report](../../reports/gb10-holdout.md) to interpret the measurements. The holdout uses patch 0114. Its guards and treatment of masked experts differ from the earlier prototype. The replay uses the same [CUPTI recorder](../gb10-direct/cost.cpp) and reuses the pilot collector's CSV, kernel classification and validation helpers.

## Review the data on any machine

From the repository root, run the summary with Python 3.

```sh
python3 harness/gb10-holdout/summary.py data/gb10-holdout
```

[requests.csv](../../data/gb10-holdout/requests.csv) pairs requests by launch letter, prompt length, repetition and input index. Each row gives both settings. The suffix `_0` means disabled and `_1` means the default. In the `master` comparison, `_0` is the earlier build. Repetition zero is a warmup. The summary counts warmups for text comparisons and excludes them from rates. It also excludes every instrumented process from performance comparisons.

- `prefill` uses the server prompt rate in tokens/s. `ttft_ms` measures client milliseconds to the first nonempty text chunk.
- `decode` divides the generated token count minus one by seconds from the first to last nonempty text chunk.
- `aggregate` divides all generated tokens by seconds from the earliest request start to the last completion in the burst. `read_bytes` gives the change in the server's Linux disk-read counter during the burst. Both values repeat for all requests in the burst.
- `same_text` compares SHA-256 hashes of the UTF-8 completion text. `repeat_0` and `repeat_1` on launch b compare with launch a in the same setting.

[ordered.csv](../../data/gb10-holdout/ordered.csv) compares requests grouped into a single native API call. Rows match by input index. `same_ids` counts equal token IDs at corresponding positions out of 128. `same_slot` records whether the server chose the same slot number. Slot numbers do not establish equal batching.

[backend.csv](../../data/gb10-holdout/backend.csv) counts kernels across all eight test cases per setting. [profile.csv](../../data/gb10-holdout/profile.csv) counts kernels launched between each request start and first text chunk and sums their durations in milliseconds. Durations can overlap. [fresh.csv](../../data/gb10-holdout/fresh.csv) counts kernels over each whole fresh process. The fresh-process digest covers counts grouped by demangled kernel name, grid and block dimensions. It excludes launch order and timing. The columns count the gate and up kernel, separate activation packing, routing, direct packing, the skipped-row cleanup kernel and the down projection. The collector identifies the direct specialization by the template arguments in its demangled CUDA name. The packing count includes only the 16,352- and 16,384-row grids.

## Build and run

Use an idle single-GPU NVIDIA GB10 with Linux on Arm64, CUDA 13.0.88, CUPTI, GCC 13.3, CMake 3.31.10, Ninja, GNU patch, Bash and Python 3. The measured driver was 580.173.02. Make CUDA libraries visible to the dynamic linker. Set `CUPTI_DIR` if CUPTI is outside the CUDA toolkit directory. Leave port 18221 free. Start with a clean environment without serving overrides.

Set `LLAMA` and `LOCALAI` to absolute paths of local Git clones of [llama.cpp](https://github.com/ggml-org/llama.cpp/commit/d6affb538d63b02a8d7166b8a0ff3a1add18d522) and [LocalAI](https://github.com/mudler/LocalAI/commit/74907abc7924d4b26ca8ee23abb9db9f955dd5e3). Fetch [the revision containing 0114](https://github.com/mudler/LocalAI/commit/6b8409fcc6aa1d01b2f21239bc9d9302c25f9e6a) in the LocalAI clone. [Generate the prompts](../extended/README.md#recreate-the-prompts), then start in the benchmark repository root.

```sh
export LLAMA LOCALAI
H="$PWD/harness/gb10-holdout"
mkdir replay-0114
cp prompts/pp*.jsonl replay-0114/
cd replay-0114
bash "$H/../extended/rtx5090/nvfp4/chunks/model.sh"
bash "$H/build.sh"
bash "$H/run.sh"
```

The [build script](build.sh) applies the 58 patches from the base revision, then 0114 and its standalone test diff. It checks the [six modified files](modified.sha256) before it compiles the server and test program for `121a`. In an empty directory, `bash "$H/build.sh" --prepare-only` stops before compilation. The standalone build omits the gRPC target.

The [runner](run.sh) verifies the mixed WhiskyAKM GGUF and workload hashes, then applies the [client changes](client.diff) to the [shared client](../extended/rtx5090/bench.py). It runs the backend tests, single-stream traces, timing runs and ordered checks. The `--pilot auto` argument leaves the server load mode at its default. For the earlier build comparison, it saves the candidate runtime, restores the original CUDA files, rebuilds and checks which CUDA library each process loads. Use a new directory for each replay.

The [collector](collect.py) checks the model, server arguments, request counts, prompt lengths, generated tokens, text hashes, zero prompt reuse, sampled server swap and kernel dispatch. To reprocess logs from the replay directory, run the following commands.

```sh
python3 "$H/collect.py" . measurements
python3 "$H/summary.py" measurements
```

The original server executable, candidate CUDA library and rebuilt earlier CUDA library had these SHA-256 hashes. Build locations and tools can affect binary hashes.

```text
bb919a1f18ba7aa4c5ed5b1b5804712795944f579798857159d2b8d009aefe1d  build/bin/llama-server
0647cd030d095dd8b425614c49c9e46377533969715e0829f8d9595e3abd35d3  enabled/bin/libggml-cuda.so
ae2d05caa7f893415251f3a9e8814ceb97de33c2c14f3bf015fe01ea02509716  build/bin/libggml-cuda.so
```
