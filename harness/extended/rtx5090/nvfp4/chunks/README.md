# Prompt batch sizes with the patched llama-server

Use the [mixed NVFP4 GGUF](../README.md) with the patched build and the four 16,384-token single-slot prompts from the [RTX 5090 workload](../../README.md). See the [build details and hashes](../../../../../data/extended/rtx5090/nvfp4/chunks/environment.txt) for the hardware and executable versions.

Use Linux, CUDA 13.2 for SM 120, CMake 3.31.6, Ninja 1.12.1, GNU patch, Python 3.13.5, and Bash. Set `R` to the absolute path of `harness/extended/rtx5090` in this repository. Copy the four prompt files into an empty working directory. Run the commands there.

```sh
cp "$R"/nvfp4/chunks/* .
cp "$R"/{headers.sh,mmvq/guard.py} .
cp "$R/bench.py" chunk.py
patch -p1 <bench.diff
grep pp16384-p1 "$R/../workload.sha256" | sha256sum -c -
bash build-patched.sh
bash model.sh
bash run-tests.sh
python3 analyze.py "$R/export.py"
```

The build pins [llama.cpp](https://github.com/ggml-org/llama.cpp/tree/87fc32a540247fdf74e0f34ed534b6790ed2501b) and [LocalAI's patches](https://github.com/mudler/LocalAI/tree/077f2948f49dbb8d9f506fdbba3e684d7332f082/backend/cpp/llama-cpp). By default, `build-patched.sh` downloads these revisions. To use local checkouts, create both archives before running the build.

```sh
git -C "$LOCALAI" archive 077f2948f49dbb8d9f506fdbba3e684d7332f082:backend/cpp/llama-cpp | gzip > localai.tar.gz
git -C "$LLAMA" archive --format=tar.gz 87fc32a540247fdf74e0f34ed534b6790ed2501b > llama.tar.gz
```

The only change to [bench.py](../../bench.py) sets `-b` and `-ub` to the same test value. Each of three rounds rotates the order of the three settings. Each start processes one warmup followed by three measured requests. All servers use one slot, a 32,768-token context, unified FP16 KV, and Flash Attention. The CPU holds `per_layer_token_embd.weight`. The client requests 128 tokens at temperature 0 with seed 1. The [model script](model.sh) checks the SHA-256 and saves the file as `v2.gguf` to keep the original loading policy.

The [analyzer](analyze.py) checks the effective batch settings, zero cached tokens and the server's prompt time against each response. It reconstructs the server's prompt batches from successive slot token counts and the final prompt length. Checkpoints can split the last batch, so the configured maximum alone does not determine the sequence. These sizes describe slot updates. They do not measure individual CUDA launches. The sampled GPU peak covers the whole server process lifetime. Keep raw logs private.

The [summary](../../../../../data/extended/rtx5090/nvfp4/chunks/summary.csv) reports medians over nine measured requests per setting. For each prompt, divide the baseline prompt time at 2,048 by the test time in the same round. Take the median across prompts within each round. The paired speedup is the median across those rounds. A ratio above 1 favors the test batch size. The hash comparison uses the full decoded output.

Rebuild the summary from the [published timings](../../../../../data/extended/rtx5090/nvfp4/chunks/timings.jsonl) in an empty directory.

```sh
mkdir results
D="$R/../../../data/extended/rtx5090/nvfp4/chunks"
cp "$D/timings.jsonl" results/
python3 "$R/nvfp4/chunks/analyze.py" --summary
diff -u "$D/summary.csv" results/summary.csv
```
