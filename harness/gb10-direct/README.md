# Replay the GB10 direct packing experiment

**Archival experiment only.** The [operator](operator.diff) assumes that all eight selected expert IDs per token are active. A masked ID (`-1`) can leave rows in the down projection unwritten. Only use the single-GPU fixture below. Do not serve other requests, split the model, enable expert caching or deploy the binary. The router selects eight indices from 256 experts in this setup. The trace did not record individual IDs.

## Check the recorded results

From the repository root, run the summary with Python 3. It reads [burst measurements](../../data/gb10-direct/bursts.csv) without a GPU.

```sh
python3 harness/gb10-direct/summary.py data/gb10-direct
```

Each row pairs the same prompt burst in modes 0 and 1. `pair` identifies the launch pair, `rep` identifies the prompt set and `matches` counts equal SHA-256 hashes of the UTF-8 completion text in input order. Repetition zero is a warmup. The summary counts it for output comparisons only. `prof` and `seeded` are separate runs.

- `prefill` is the median server prompt rate across requests, in tokens/s.
- `ttft_ms` is the median client time to the first nonempty text chunk, in milliseconds.
- `decode` is the median of 127 divided by seconds from the first to the last text chunk, in tokens/s.
- `aggregate` divides all generated tokens by seconds from the earliest request start to the last completion. It includes prompt processing.

[Profile rows](../../data/gb10-direct/profile.csv) count launches and sum kernel durations in milliseconds. [Shadow checks](../../data/gb10-direct/shadow.csv) count byte comparisons of the packed buffers. [Repeat counts](../../data/gb10-direct/repeats.csv) compare the same concurrent requests across launches a and b of each mode. See the [report](../../reports/gb10-direct.md) for the comparison limits.

## Recreate the run

Use an idle NVIDIA GB10 with Linux on Arm64, CUDA 13.0.88, CUPTI headers and library, GCC 13.3, CMake 3.31.10, Ninja, GNU patch, Bash and Python 3. The measured driver was 580.173.02. Make CUDA libraries visible to the dynamic linker. Set `CUPTI_DIR` if CUPTI is outside the CUDA toolkit directory. Leave port 18221 free and use a clean environment without serving overrides.

[Generate the workload](../extended/README.md#recreate-the-prompts) in a clean checkout. Use local Git clones of [llama.cpp](https://github.com/ggml-org/llama.cpp/commit/d6affb538d63b02a8d7166b8a0ff3a1add18d522) and [LocalAI](https://github.com/mudler/LocalAI/commit/afefec7eb9a389dea0f902e233c8cd8aa53c5e6c) that contain these revisions. Start at the benchmark repository root with `LLAMA` and `LOCALAI` set to the absolute paths of the two clones.

```sh
export LLAMA LOCALAI
H="$PWD/harness/gb10-direct"
mkdir replay-gb10
cp prompts/pp*.jsonl replay-gb10/
cd replay-gb10
bash "$H/../extended/rtx5090/nvfp4/chunks/model.sh"
bash "$H/build.sh"
bash "$H/run.sh"
```

The [model script](../extended/rtx5090/nvfp4/chunks/model.sh) downloads the 33,913,089,888-byte mixed WhiskyAKM GGUF as `v2.gguf`. The [build](build.sh) applies the 56 LocalAI patches, then the experimental changes. It checks the three [source hashes](modified.sha256) before building the standalone server for `121a`. In a separate empty directory, `bash "$H/build.sh" --prepare-only` stops before CMake. The CUDA changes adapt ggml code under the [MIT license](LICENSE.ggml).

The [runner](run.sh) verifies prompt and model hashes and applies [two client changes](client.diff) to the [shared workload client](../extended/rtx5090/bench.py) to record switches and preload the [profiler](cost.cpp) only for the trace runs. Each launch starts a new process. The client sends streaming completions to the standalone server. The `--pilot auto` argument leaves the server's load mode at its default.

The experiment uses three values of `PROBE_PACK`. Mode 0 retains the existing operator path. Mode 1 enables the direct kernel. Mode 2 runs a synchronous byte comparison against the original packer with CUDA graphs disabled.

The [extractor](extract.py) writes CSVs to `measurements/`. It requires the same server command, mode, prompt lengths and request counts. It checks for zero cached tokens, 128 generated tokens, zero growth in server disk-read bytes across bursts and zero sampled process swap. It rejects missing dispatch evidence or mismatched shadow buffers. To reprocess local logs from the replay directory, run the following commands.

```sh
python3 "$H/extract.py" . measurements
python3 "$H/summary.py" measurements
```

The original release build produced these SHA-256 hashes. The toolchain and build directory can affect them.

```text
7a3669513e90f795e159a87d3f3a84288ee68481e5ca602970b8b4327c51a762  build/bin/llama-server
2e4d24325ba53a17a78b81dad2d8ade8481b21e99d54e4f1f3e368fef89be8d8  build/bin/libggml-cuda.so
```
