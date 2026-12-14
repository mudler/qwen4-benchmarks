# Qwen4 FP4 expert tests

This experiment changes one component at a time in the LocalAI-patched llama-server. It uses [WhiskyAKM's mixed GGUF](https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/tree/7bf7807b760670652d8f68e5255837e0e063e46a) and a derived file. The derived file is a lossy requantization of the routed down weights from Q5_K to NVFP4. It has no connection to the calibration or the encoding of Basalt's native pack. We do not distribute the derived weights.

## Prepare

Use a fresh directory on Linux. Set `H` to the absolute path of this repository's `harness/extended` directory. Set `P` to the directory with the [generated prompts](../README.md). Set `LOCALAI` and `LLAMA` to Git clones of [LocalAI](https://github.com/mudler/LocalAI/tree/d946572e06c800d37da341cef4dd672adf343543) and [llama.cpp](https://github.com/ggml-org/llama.cpp/tree/d6affb538d63b02a8d7166b8a0ff3a1add18d522). Use Bash, Python 3, GNU patch, a CUDA 13 toolkit, GCC, OpenMP, CMake and Ninja. Reserve enough disk space for the two model files, builds and reference log probabilities.

The clean build and format conversion need only the public pins. The experimental build also needs three patch files, two test diffs and a standalone test source. These files are **not included**. The [manifest](experimental.sha256) identifies the exact versions by hash. Without these files, use the clean build to compare the two formats and use the published timings to reproduce the switch summaries.

```sh
cp "$H"/experts/* .
cp "$H"/rtx5090/{mmvq/guard.py,nvfp4/tensors.py,compile-trace.sh} .
cp "$H/rtx5090/bench.py" runner.py
patch -p1 <runner.diff
cp "$P"/pp*-p1-r*.jsonl .
grep -- '-p1-' "$H/workload.sha256" | sha256sum -c -
git -C "$LOCALAI" archive d946572e06c800d37da341cef4dd672adf343543:backend/cpp/llama-cpp | gzip > localai.tar.gz
git -C "$LLAMA" archive --format=tar.gz d6affb538d63b02a8d7166b8a0ff3a1add18d522 > llama.tar.gz
bash model.sh
ARCH=121a J=16 bash build.sh
bash convert.sh
```

For the RTX 5090, use `ARCH=120 J=12` on both build commands and `--device rtx5090` for analysis. The converter reads each routed down projection through the pinned Q5_K decoder, then divides the floats by a per-expert scale before using ggml's reference NVFP4 encoder. That scale is the expert's largest absolute weight divided by 1,440 (6 times 240). This avoids the pinned encoder's treatment of the top E4M3 exponent. A zero expert uses a scale of 1. The script adds one 256-element scale tensor per layer. It records relative L2 reconstruction error against decoded Q5_K. The [independent verifier](verify.py) checks payload SHA-256 values, shapes and storage types and requires the exact set of 40 changed weights and 40 new scale tensors. Keep assertions enabled.

To compare weights with the public build, run these commands after conversion. For the full experiment, skip this block.

```sh
mkdir -p control
cp -a build/bin control/
for i in 1 2 3; do
  arms="mixed-clean down-clean"
  if [ "$i" = 2 ]; then arms="down-clean mixed-clean"; fi
  bash timings.sh "$i" "$arms"
done
python3 "$H/experts/analyze.py" --device gb10 --raw . --formats-only --out results
bash quality.sh mixed-clean mixed save
bash quality.sh down-clean mixed compare
```

## Full experiment

Place the six matching experimental files beside the scripts before continuing from the clean build. The experiment script saves the clean binary and libraries under `control/bin`, applies 0111, 0112 and 0113 in that order, adds the two test diffs and rebuilds.

```sh
sha256sum -c experimental.sha256
ARCH=121a J=16 bash experiment.sh
bash linkage.sh
bash check.sh
bash timings.sh trace
for i in 1 2 3; do bash timings.sh "$i"; done
bash quality.sh
python3 "$H/experts/analyze.py" --device gb10 --raw . --out results
```

The timing script rotates fresh starts in three rounds. Each start measures 512, 4,096 and 16,384 input tokens with one warmup and three measured prompts per length. Requests use the existing single-slot completion client with temperature 0, seed 1, no prompt reuse and up to 128 generated tokens. All conditions use batch and microbatch limits of 2,048, 32,768 context tokens, FP16 KV, Flash Attention, CPU placement of `per_layer_token_embd.weight` and no repacking.

The clean arm uses the original pinned LocalAI patch stack. Off uses the experimental build with all three switches disabled. The other arms each enable one switch. Routes reuses the assignment of routed tokens within an evaluation. Gather packs a broadcast FP4 row once per token. BF16 rounds the intermediate to BF16 before the down input is quantized to FP4. That switch targets the derived file only. Compare clean versus off to measure costs of changes to the disabled path. Compare each enabled arm to off on the identical file.

The trace step uses a separate run with the launch recorder and a seeded temperature 0.7 request after the 4,096-token warmup. Raw logs can contain local paths, GPU process information and generated text. Keep them private. Log messages and direct launches indicate dispatch. They do not measure instruction counts or device occupancy.

The quality script uses the text of the 16,384-token warmup. It scores the second half of four 2,048-token windows with llama-perplexity. Each window contributes 1,023 next-token comparisons. It compares mixed to down, then down to BF16 on down. Each reference also has an identity check to expose the effects of compressed reference log probabilities. Treat this as a small diagnostic on Python documentation. It cannot establish general model quality.

## Recalculate the results

The [analyzer](analyze.py) checks the selected executable, weights, flags, and command line. It compares each server prompt time with the corresponding response. Prefill divides the uncached input tokens by the server prompt time. Decode divides 127 tokens by the client's first-to-last text interval. TTFT starts before the client sends the request. The summary gives medians over nine measured requests per length and arm.

For each input and round, `contrasts.csv` divides the test rate by the matching reference rate. Take the median across the three inputs, then across the three rounds. A ratio above 1 favors the test. The equal output count compares SHA-256 hashes of the complete decoded text.

Set `D` to the [RTX 5090](../../../data/extended/experts/rtx5090/) or [GB10](../../../data/extended/experts/gb10/) results directory. Regenerate the summary and comparisons from the published JSONL with Python 3.

```sh
python3 "$H/experts/analyze.py" --timings "$D/timings.jsonl" --out results
diff -u "$D/summary.csv" results/summary.csv
diff -u "$D/contrasts.csv" results/contrasts.csv
```

See the [GB10 gather follow-up](qualify.md) for the extra single-stream trials, concurrent prompts and dispatch probe.
