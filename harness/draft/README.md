# Qwen4 single-stream MTP on RTX 5090

Compare the stock llama.cpp server and the same server with the standard LocalAI patch series. Each runs with and without built-in multi-token prediction (MTP). The patched arm runs the standalone server. It excludes the LocalAI API and all experimental expert patches.

The [APEX I Balanced model](https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF/tree/17f573d037559d453433d03d220db4be3222565b) has SHA-256 `09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0`. Use the same [llama.cpp revision](https://github.com/ggml-org/llama.cpp/tree/d6affb538d63b02a8d7166b8a0ff3a1add18d522) for both builds. Apply the [LocalAI series](https://github.com/mudler/LocalAI/tree/d946572e06c800d37da341cef4dd672adf343543/backend/cpp/llama-cpp) only to the patched build.

## Replay

Set H to this repository's harness directory and P to the generated benchmark prompts. Set LLAMA and LOCALAI to clones of the two repositories. Run the following in a fresh directory on Linux with Bash, Python 3, GNU patch, CMake, GCC, Ninja and CUDA 13.2.

```sh
set -euo pipefail
cp "$H"/draft/{*.sh,export.py,runner.diff} .
cp "$H"/extended/rtx5090/mmvq/guard.py .
cp "$H"/extended/rtx5090/bench.py runner.py
patch -p1 <runner.diff
cp "$P"/pp*-p1-r*.jsonl .
grep -- '-p1-' "$H/extended/workload.sha256" |sha256sum -c -
git -C "$LOCALAI" archive d946572e06c800d37da341cef4dd672adf343543:backend/cpp/llama-cpp | gzip >localai.tar.gz
git -C "$LLAMA" archive --format=tar.gz d6affb538d63b02a8d7166b8a0ff3a1add18d522 >llama.tar.gz
mkdir upstream
tar xf llama.tar.gz -C upstream
ARCH=120 J=12 bash "$H"/extended/experts/build.sh
cp "$H"/draft/run.sh .
bash stock.sh
bash model.sh
bash run.sh
python3 export.py --raw . --out results
```

The measured patched executable and libraries came from the clean control in the expert experiments. To regenerate the table using the published request records, run `python3 harness/draft/export.py --out data/draft` from the repository root.

## Measurement

Each trial starts fresh server processes in the order in [run.sh](run.sh). One slot has a 32,768-token context. Flash attention and unified KV are enabled. K and V are F16. Batch and microbatch each hold 2,048 tokens. The per-layer embedding tensor stays on the CPU. MTP adds `--spec-type draft-mtp` with the pinned default draft length. Off omits that argument.

Each process receives one warmup (rep 0) and three measured prompts at each length. Trials repeat the same three prompts. Temperature is zero and seed is 1. Requests disable prompt caching and cap output at 128 tokens. The parser verifies zero cache hits, prompt counts, usage, output hashes, slot configuration and the draft counts in both the API response and the server log. The summary takes the median client decode rate over full-length measured completions. It divides actual generated tokens minus one by the time from the first to the last nonempty streamed text. It sums drafted and accepted token counts over the same requests. Output hashes refer to the UTF-8 bytes of concatenated streamed text.
The matches_off column counts identical output hashes in full-length MTP and off requests from the same server, trial, prompt length and repetition.
