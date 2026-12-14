# Basalt prompt paths on one RTX 5090

Each condition runs the same instrumented [Basalt v0.7.3 build](https://github.com/jesdga95/basalt/tree/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af) with the same [Qwen4-35B-A3B-NVFP4.basalt pack](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/4fb875b2d5464e9e0db9071a43d78f9786720b03). The first three conditions vary the prompt path for routed experts and its memory plan. The fourth tests a smaller chunk size under the default policy.

| Arm | Change from default | What it tests |
| --- | --- | --- |
| flat | None | Basalt chooses the path for each chunk. |
| grouped | Set `Q4_TEST_GROUPED` to 1 | Disable the flat layout. Keep grouped FP4 products where eligible. |
| mmq | Set `Q4_TEST_MMQ` to 1 | Raise the minimum FP4 chunk to 32,769 rows, above the 32,768-token context. Use MMQ on the same weights. |
| chunks | Pass `--prefill 2048` | Limit the chunk to 2,048 rows. This can change the dispatch path as well as scheduling. |

The two environment variables exist only in the [instrumentation patch](instrument.diff). The patch applies to the pinned source with zero lines of context. It changes eligibility during both buffer allocation and execution. Treat each contrast as a change to the whole prompt path. For example, the flat path can change grouping, synchronization, intermediate precision, scratch space and expert transfers together.

## Reproduce

Use an empty working directory and Bash on Linux x86-64. Set `H` to the absolute path of this repository's `harness/extended` directory. Install CUDA 13.2 and use an SM 120 card. See the [build and hardware details](../../../data/extended/basalt-fused/environment.txt) for file hashes. The run used CMake 3.31.6, Ninja 1.12.1 and GCC 14.2.0. Generate the prompts and check outputs with CPython 3.12.3 and tokenizers 0.22.2. The timing client used Python 3.13.5 and only its standard library.

```sh
cp "$H"/basalt-fused/* .
cp "$H"/native/{check,encode,native}.py "$H"/workload.py "$H"/rtx5090/mmvq/guard.py .
patch -p1 <guard.diff
curl -fsSL https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/resolve/be0314cb8e869650794a139c336a62af475ec561/tokenizer/tokenizer.json -o tokenizer.json
echo 'acfb8b5f1aefe5b6705cb33f4bd82e0525efcd6c26658f26a15397696983262e  tokenizer.json' | sha256sum -c -
python3 prepare.py tokenizer.json
(cd prompts && sha256sum -c "$H/workload.sha256")
echo '723ae9ce769dec7abf99c89d2aab7868b7f74954b5008c62fbec1e6471a9e0dc  ids.json' | sha256sum -c -
bash build.sh
bash model.sh
bash run.sh
python3 analyze.py
```

The [runner](run.sh) uses four rounds. Each arm occurs once per position. Across the four rounds, each arm immediately follows each other arm once. Each arm starts a fresh process with [one session, FP16 KV, and RAM lookup tables](arm.sh). All arms disable speculation and prompt caching. The guard checks GPU and CPU competition during each run. Its patch adds per-sample diagnostics without changing the rejection thresholds. We excluded an earlier pilot because other processes used more than one CPU core. Logs under `runs/` include local paths and token IDs. Keep them private.

The [native client](../native/native.py) requests 128 tokens at temperature 0 with seed 1. Each process receives 512-, 4,096- and 16,384-token prompts in that order. Rep 0 warms up each length. Reps 1–3 are the existing prompts. Reps 4–7 add four passages at 4,096 tokens because the original set included a repetitive output. The [event checker](../native/check.py) records anomalies and the SHA-256 of decoded output with special tokens retained.

## Read the measurements

The [analyzer](analyze.py) verifies the 40 ordered layer markers per chunk. It records chunk sizes, path counts, and streamed layer counts. It also counts flat layers whose dimensions select [Tensor Memory Accelerator transfers in `run_batch`](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/prefill/moe_fp4.cu#L1765). Markers count source-level dispatches. They do not measure instruction counts or device occupancy. Logging adds one line per layer per chunk to each timed run.

The [server timer](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/program/serve/request_prefill.cpp#L94-L104) ends after the prompt read. The first decode window processes the last prompt token. The `DONE` record reports the full fresh prompt count. The `prefill_tps` column follows the original benchmark and uses that count divided by `prompt_ms` in seconds. The `dispatched_tps` column uses the rows observed in prompt kernels. TTFT and decode speed use the [native client timings](../native/README.md).

The [summary](../../../data/extended/basalt-fused/summary.csv) excludes warmups. If one response fails the checks, the summary excludes that prompt across all arms and rounds. Absolute rates are medians over retained requests. For each round, divide each arm's prompt time by the default prompt time for the identical input. Take the median across those ratios and then the median across rounds. A `paired_default_speedup` above 1 favors the default. The `trial_min` and `trial_max` columns give the range of the round medians. Equal hashes establish identical decoded text only.

The [contrasts.csv](../../../data/extended/basalt-fused/contrasts.csv) file uses the same paired ratios. Each ratio divides the other arm's time by the reference time. A value above 1 favors the reference.

To regenerate the summary from the [published timings](../../../data/extended/basalt-fused/timings.jsonl), use an empty working directory.

```sh
mkdir results
cp "$H/../../data/extended/basalt-fused/timings.jsonl" results/
python3 "$H/basalt-fused/analyze.py" --summary
diff -u "$H/../../data/extended/basalt-fused/summary.csv" results/summary.csv
diff -u "$H/../../data/extended/basalt-fused/contrasts.csv" results/contrasts.csv
```
