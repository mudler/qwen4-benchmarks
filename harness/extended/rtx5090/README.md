# RTX 5090 tests

The stock and patched backend tests use llama-server at [87fc32a](https://github.com/ggml-org/llama.cpp/commit/87fc32a540247fdf74e0f34ed534b6790ed2501b).
The patched build adds the [LocalAI patch series](https://github.com/mudler/LocalAI/tree/077f2948f49dbb8d9f506fdbba3e684d7332f082/backend/cpp/llama-cpp/patches).
The separate localai rows below include the HTTP API and gRPC server.

The test machine has an RTX 5090 (32 GiB), 14 virtual CPUs and 23 GiB of host RAM.
The build uses CUDA 13.2, SM 120, CMake 4.5.1 and Ninja 1.13.2.
The driver version is 620.70.06.

Copy this directory into an empty working directory. Place quality.py and summary.py from the parent directory one level above it. Generate the workload there with [workload.py](../workload.py).
Check the prompt files against [workload.sha256](../workload.sha256). Use Linux with Python 3.11 or later, GNU patch and a CUDA compiler.

```sh
bash reproduce.sh
bash check-kernels.sh
python evidence.py .
```

## Kernel checks

[checks.jsonl](../../../data/extended/rtx5090/checks.jsonl) records the test totals and selected CUDA launches.
The trace library observes separate correctness runs. The timing runs omit it.

- Patch 0097 fuses normalization for hyper-connection layers. The test compares seven cases with CPU results and checks three cases for exact agreement.
- Patch 0096 changes the lightning indexer for two to seven tokens. The test adds 18 cases to the standard suite. Three more launches verify the selected kernel with 2, 4 and 6 tokens.
- [kernels.csv](../../../data/extended/rtx5090/kernels.csv) contains microseconds per operation from test-backend-ops. The input has four heads of 128 components and F32 keys. Each of six repetitions runs off then on. A final off run brackets the last on run. The one-token case is the control.

## Server measurements

Use one GPU job at a time. Each configuration starts a new server. Each prompt size gets one warmup burst and three measured bursts.
The server uses a unified pool of 32,768 tokens, F16 KV, flash attention and batches of 2,048 tokens.
Each request disables prompt reuse and sets temperature to zero, seed to one and the output limit to 128 tokens.
The client measures time to first text and time per output token from the first to last nonempty chunk.
The server reports prompt speed separately. The client includes prompt time in total throughput.

The resident configurations use `-lm none -lzm off` with the per-layer embedding table (PLE) on the CPU.
The table occupies 10,986.57 MiB. Both servers report 24,042.35 MiB of CUDA model weights and 333.44 MiB in CUDA host buffers.
All 42 layers use the GPU. The pilot runs permit lazy reads of the PLE table.
The patched pilot uses automatic loading. The stock pilot disables ordinary memory mapping but still maps the PLE table.
The pilot measures the cost of lazy reads. The two pilot configurations differ and cannot establish the effect of the patches.

```sh
python bench.py patched --pilot auto
python bench.py stock --pilot none
python bench.py patched --name resident-patched
python bench.py stock --name resident-stock
python bench.py stream --lengths 512
python bench.py hc
for arm in stock patched; do
    python bench.py "$arm" --slots 4 --lengths 512
done
python export.py runs/stock-p1 runs/patched-p1 >pilot.jsonl
python memory.py runs/stock-p1 runs/patched-p1 >pilot-memory.csv
python export.py runs/resident-* runs/stream-p1 runs/hc-p1 runs/*-p4 >requests.jsonl
python memory.py runs/resident-* runs/stream-p1 runs/hc-p1 runs/*-p4 >memory.csv
```

Use [summary.py](../summary.py) on requests.jsonl. In memory.csv, GPU peak covers the whole server lifetime.
Other peaks cover the burst. Linux reports process RSS and anonymous, file, swap, pinned and locked pages separately.
The CUDA host allocation may not appear in VmPin or VmLck. Read MiB counts process storage reads during the burst.
Model downloads ran in the background. Disk contention and the state of the page cache can affect tests that read weights during requests.

The stream configuration forces expert streaming with a 16 GiB device cache and a 4 GiB host cache.
The model fits with all experts on the GPU when the PLE table stays on the CPU.
This experiment measures the cost of deliberately reducing the expert memory budget.
The hc configuration enables patch 0097. All other switches keep their defaults.

```sh
for arm in stock patched; do
    python bench.py "$arm" --slots 8 --lengths 512
done
python bench.py index --slots 4 --lengths 512
python export.py runs/resident-* runs/stream-p1 runs/hc-p1 runs/*-p4 runs/*-p8 >requests.jsonl
python memory.py runs/resident-* runs/stream-p1 runs/hc-p1 runs/*-p4 runs/*-p8 >memory.csv
```

The index configuration enables patch 0096. The third patched eight-slot burst overlaps package extraction.
The summary keeps that sample. See the full range before comparing the medians.

## Output checks

The request rows contain SHA-256 hashes of the UTF-8 response text. The counts include warmups.
Stock and patched servers agree on all 12 one-slot responses. At four slots they agree on 4 of 16 responses. At eight slots they agree on 3 of 32.
Concurrent requests change how the server batches work. These tests do not isolate the cause of the text differences.

At one slot, patch 0097 changes prefill speed from 6,494 to 7,069 tokens/s at 512 tokens.
The 4,096-token case changes from 12,699 to 12,564 tokens/s. The 16,384-token case changes from 13,694 to 13,131 tokens/s.
All 12 text hashes agree. The stream run matches all four corresponding 512-token hashes.
For patch 0096, 3 of 16 hashes agree between the four-slot runs.
The median changes from 144.70 to 144.89 tokens/s per stream.

Separate four-slot diagnostics use `--trace --rounds 0 --slots 4 --lengths 512`.
With patch 0096 off, the trace shows 70 vector launches and no four-token tile launches.
With it on, the trace shows 80 four-token tile launches and no vector launches.
These counts include CUDA graph recording. They exclude graph replays.

## LocalAI frontend and expert placement

Run [build-frontend.sh](build-frontend.sh) after the backend build on Debian 13.
It downloads the [LocalAI v5.2.0 frontend](https://github.com/mudler/LocalAI/releases/tag/v5.2.0) and checks its SHA-256 digest.
It builds the gRPC service from the same LocalAI commit and links the patched CUDA libraries above.
[frontend.sh](frontend.sh) and [qwen4.yaml](qwen4.yaml) specify the server and model settings.

```sh
bash build-frontend.sh
python bench.py localai --name frontend-real
python bench.py stream --name stream20 --device 20480 --host 3072 --lengths 512
python bench.py ram --name ram4 --cpu 4 --lengths 512
python bench.py stockram --name stockram4 --cpu 4 --lengths 512
```

The LocalAI frontend reports no usable token count in the final streaming chunk in this setup.
The client reads prompt and output counts from the gRPC timing log for each request.
Every measured request processed the full prompt. All nine measured responses match the stock one-slot output hashes.
The frontend warmup includes model loading. Its process memory counters exclude the child server, so memory.csv covers only direct backend runs.

The larger stream20 cache uses 20 GiB on the GPU and 3 GiB on the host.
The device reports 98.92% hits for small batches. The host cache misses on all 1,793 device misses.
The process reads 2,520, 1,902 and 1,276 MiB during the three measured requests.
The combined cache size exceeds the expert weights. This does not guarantee that each expert stays in one cache.
The experiments with four CPU expert layers use `-ncmoe 4` instead. They keep the PLE table in RAM.

Use the following commands to combine the main series.

```sh
set -- runs/resident-patched runs/resident-stock runs/stream-p1 runs/hc-p1 \
       runs/stock-p4 runs/patched-p4 runs/stock-p8 runs/patched-p8 runs/index-p4 \
       runs/stream20 runs/ram4 runs/stockram4
python export.py "$@" runs/frontend-real >requests.jsonl
python memory.py "$@" >memory.csv
```

## Repeats

Repeat the four-slot bursts with the same three prompt sets twice. Compare request 1 with 4, 2 with 5 and 3 with 6 for each stream.
The comparison uses SHA-256 of the UTF-8 output. It does not compare token scores.

```sh
python bench.py patched --name repeat-p4 --slots 4 --lengths 512 --rounds 6
python bench.py index --name repeat-index --slots 4 --lengths 512 --rounds 6
python bench.py patched --name repeat-p8 --slots 8 --lengths 512
python bench.py stock --name repeat-stock-p8 --slots 8 --lengths 512
python parity.py runs/repeat-p4 runs/repeat-index >p4-parity.csv
python export.py runs/repeat-* >repeats.jsonl
python memory.py runs/repeat-* >repeat-memory.csv
```

With patch 0096 off and on, 10 of 24 measured responses match across settings.
When each setting repeats the same requests, 2 of 12 match with the patch off and 3 of 12 with it on.
Output varies even when the switch stays fixed. Median decode speed changes from 146.45 to 145.26 tokens/s per stream.
The isolated indexer speedup does not establish a server speedup.

Without package extraction, eight-slot throughput is 509.80 tokens/s for stock and 575.21 for the patched server.
Per-stream decode is 86.82 and 106.24 tokens/s respectively. Six of 24 measured output hashes match.
The [repeats](../../../data/extended/rtx5090/repeats.jsonl) stay separate from the first series.

## CUDA dispatch

Use separate diagnostic runs to record which kernels execute. These runs include a 512-token prompt, a 4,096-token prompt and 128 generated tokens for each.

```sh
python bench.py patched --trace --name trace-default --lengths 512 4096 --rounds 0
python bench.py patched --trace --name trace-switches --lengths 512 4096 --rounds 0 \
    --switch MMQ_STREAM_K_ORDER --switch SMALL_K_INCLUSIVE --switch SPLIT_GATE
python launch-counts.py runs/trace-default runs/trace-switches >launch-counts.csv
```

[Launch counts](../../../data/extended/rtx5090/launch-counts.csv) include graph capture and exclude replay.
Patch 0010 changes 460 of 1,940 quantized matrix multiplication launches to the JIWZ tile order.
The other 1,480 launches keep the IWZJ order.
No fused gate operation takes the short-row path in the default run.
Patch 0025 makes 165 of 330 fused gate launches eligible for patch 0024.
Those 165 launches use Q5_K or Q6_K weights and a row length of 2,048. The Q8_0 gates keep the long-row path.
Patch 0012 cannot reduce padding at this model's grouped-query ratio of eight.

## CUDA switches on APEX

Each launch starts the patched server with one slot. The script runs three prompts twice at each length after a warmup.
The [comparison](../../../data/extended/rtx5090/switch-comparison.csv) brackets candidates with two reference launches.
The [summary](../../../data/extended/rtx5090/switch-summary.csv) reports ranges and omits rates for incomplete or invalid cells.
The [request rows](../../../data/extended/rtx5090/switches.jsonl) include the failed samples.
A model download overlapped the early launches. In particular, [memory samples](../../../data/extended/rtx5090/switch-memory.csv) show up to 825 MiB of process swap for the first control.
Small timing differences need a repeat under stable conditions.

| Patch | Setting | Median decode at 512 / 4,096 / 16,384 tokens (tokens/s) | Matching measured responses against both references |
|---|---|---|---|
| Defaults | Control A | 235.08 / 223.30 / 220.03 | |
| 0010 | Column order | 243.82 / excluded / 228.25 | 2/18 |
| 0097 | Hyper-connection normalization | 243.21 / 236.12 / 230.75 | 18/18 |
| Defaults | Control B | 243.79 / 236.24 / 230.01 | |
| 0025 | Inclusive A | 236.54 / 229.68 / 223.59 | 18/18 |
| 0025 + 0024 | Inclusive with split gate | 241.46 / 234.24 / 226.92 | 18/18 |
| 0025 | Inclusive B | 239.21 / 230.80 / 225.51 | 18/18 |
| 0014 | Weight staging off | 231.73 / 222.29 / 222.08 | 18/18 |
| Defaults | Control C | 241.24 / 232.31 / 223.25 | |

Patch 0010 changes the order of quantized matrix multiplication tiles. Forcing it produced a repeated `01-` fragment twice on the same 4,096-token prompt.
The two surrounding controls produced identical text without that loop. A change in the generated text alone cannot establish a kernel error.

Patch 0097 applies to prompts of at least 32 tokens. It quantizes the normalized residual stream directly, skipping separate RMS_NORM and multiplication nodes.
DSV4_HC_PRE recomputes the normalization. Its 4,096-token prefill median reached 12,937 tokens/s, compared with 11,675 and 12,653 in controls A and B.
At 16,384 tokens it reached 13,485 against 13,642 and 13,622.

The split gate improved decode relative to both inclusive controls. It failed to beat control B at any length.
Patch 0014 stages weight rows before the programmatic dependent launch wait. Disabling it reduced median decode at all three lengths against controls B and C.
These measurements do not support changing the defaults.

Keep [quality.py](../quality.py) and [summary.py](../summary.py) in the parent directory of the scripts.
Run the following before starting the Q8 tests.

```sh
bash switches.sh
python switch-export.py >switches.jsonl
python switch-summary.py <switches.jsonl >switch-comparison.csv
python ../summary.py switches.jsonl >switch-summary.csv
python memory.py runs/switch-* >switch-memory.csv
python screen.py $(dirname runs/*/results.jsonl) >screen.jsonl
```

The [screen](../../../data/extended/rtx5090/screen.jsonl) checks 278 complete responses, including matches by SHA-256 digest.
Only prefixes of 243 other responses were available, mainly for concurrent runs and expert offload.
The two 0010 repetitions were the only flags. The check detects simple text loops and cannot assess answer quality.

## Q8_0

Use [q8.sh](q8.sh) to download and verify both shards of [Unsloth Q8_0](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/Q8_0).
These measurements use the same prompts, sampling settings, token budgets and server builds as APEX.
Q8_0 needs a different placement. The per-layer embedding table occupies 20,752.42 MiB and the active routed expert weights occupy 32,640 MiB. The files include another 816 MiB of routed experts for an unused prediction layer.
Neither the GPU nor host RAM can hold all the experts on its own.

The main placement computes the first nine layers of routed experts on the CPU. The standalone servers report 27,719.03 MiB of CUDA model buffers and 7,859.31 MiB of CUDA host model buffers.
The `-lm none` option disables ordinary memory mapping. With `-lzm auto`, both servers still map the PLE table and load its rows on demand.
The LocalAI frontend uses `mmap: false`, `lazy_mode:auto` and `n_cpu_moe:9`.
Expect storage reads during requests. The server does not preload the entire PLE table.
The seven-layer diagnostic moves another 1,632 MiB of expert weights to the GPU.

```sh
bash q8.sh
bash q8runs.sh
bash q8-extra.sh
set -- runs/q8-patched runs/q8-stock runs/q8-api runs/q8-stream runs/q8-ram7 \
       runs/q8-ram-p4 runs/q8-ram-p8 runs/q8-stockram-p4 runs/q8-stockram-p8
mkdir -p q8
python export.py "$@" >q8/requests.jsonl
python ../summary.py q8/requests.jsonl >q8/summary.csv
python memory.py "$@" >q8/memory.csv
python screen.py "$@" >q8/screen.jsonl
python stream.py runs/q8-stream >q8/stream.csv
python stream.py runs/stream-p1 runs/stream20 >stream.csv
python launch-counts.py runs/trace-default runs/trace-switches runs/trace-hc-pdl runs/q8-trace >launch-counts.csv
```

The [stream counters](../../../data/extended/rtx5090/stream.csv) for APEX and [Q8_0](../../../data/extended/rtx5090/q8/stream.csv) include warmup.
The host hit count covers misses on the device for batches of up to eight tokens.
The last three columns count large uploads, their storage reads in GiB and time spent reading.
Process counters in [memory.csv](../../../data/extended/rtx5090/q8/memory.csv) cover the entire request, including PLE reads. Measured bursts exclude the model load.

The 24 GiB GPU and 8 GiB host cache run used direct I/O.
The host cache served 51 of 3,094 device misses. The three measured bursts read 5,553, 5,182 and 3,890 MiB from storage.
One of the three measured response hashes matched the nine-layer CPU configuration. No swap appeared in the process samples.

### CPU scheduling and comparisons

All 12 one-slot responses including warmups match across the two standalone servers and the LocalAI API with nine CPU layers.
The first series has a large decode difference between the API and standalone servers. **Do not infer an API speedup.**
The guest saw different levels of CPU contention during the separate server runs.
[Steal time](../../../data/extended/rtx5090/q8/steal.csv) measures the share of aggregate guest CPU time that the hypervisor spent elsewhere.
The initial stock measurements saw 1.355% to 3.541% steal. The API saw at most 0.023%.
The earliest patched measurements have no steal samples. Samples for 16,384 tokens show 1.80% to 2.64%.
The correlation does not isolate a cause.

The guest exposes one NUMA node with 14 virtual cores.
All three logs report 14 generation threads, 14 batch threads, a unified KV cache and 32,768 tokens for a single slot.
The gRPC log confirms nine CPU expert layers. It does not print all resolved settings.
The YAML requests flash attention, F16 keys and values and batches and microbatches of 2,048 tokens.
The standalone logs confirm these settings. The standalone command disables weight repacking and the gRPC service keeps its default.
The Q8_0 API memory samples track the gRPC child. The first warmup starts before that process exists and has no memory row.

Record CPU counters during the run, then use [steal.py](steal.py) to match the enclosing intervals to each request burst.
Sampling began during the first 16,384-token warmup, with one-second intervals. A second sampler started during the API test with 250 ms intervals.
Rates use the first eight counters of the aggregate `cpu` line. The numerator is the change in the eighth counter.

```sh
while true; do date +%s.%N; head -1 /proc/stat; sleep 0.25; done > q8-cpu.log &
sampler=$!
# Run the Q8 tests here.
kill "$sampler"
python steal.py runs/q8-* >q8/steal.csv
```

### CUDA activation

The [dispatch counts](../../../data/extended/rtx5090/launch-counts.csv) include two more untimed diagnostics.
The APEX run with patch 0097 enabled and 0014 disabled records 316 normalization quantization launches and 316 corresponding pre kernels.
All 3,229 observed quantized matrix-vector launches have staging disabled, compared with all 3,229 enabled in the control.

The Q8_0 trace uses one 512-token prompt with the 0010, 0024, 0025 and 0097 switches on.
It records 120 JIWZ launches out of 988, and 158 launches of each 0097 kernel.
All 84 fused gates keep the long-row kernel even with 0025 enabled. There is no short-row gate to split with 0024.

### Q8_0 controls

The [repeat series](../../../data/extended/rtx5090/q8/diagnostics-summary.csv) reverses the order of the standalone servers and keeps the original nine CPU expert layers.
At 512 tokens, stock decode changed from 20.92 to 34.57 tokens/s. Patched decode changed from 20.83 to 17.03.
The repeated runs saw 0.927% to 4.892% CPU steal across the three prompt sizes.
The measurements are too variable to support a speedup claim for the patch set.

Moving two expert layers back to the GPU left 1,024 MiB of headroom at the measured peak.
The seven-layer CPU run decoded at 43.13 tokens/s with a range of 35.33 to 49.49.
All three measured response hashes differed from the nine-layer run. The text loop screen flagged none of them.

```sh
bash q8-repack.sh
set -- runs/q8-repeat-* runs/q8-repack
python switch-export.py "$@" >q8/diagnostics.jsonl
python ../summary.py q8/diagnostics.jsonl >q8/diagnostics-summary.csv
python memory.py "$@" >q8/diagnostics-memory.csv
python screen.py "$@" >q8/diagnostics-screen.jsonl
```

The separate `--repack` diagnostic retained the same CUDA host buffers and decoded at 36.22 tokens/s.
The [Q8_0 repack dispatch](https://github.com/ggml-org/llama.cpp/blob/87fc32a540247fdf74e0f34ed534b6790ed2501b/ggml/src/ggml-cpu/repack.cpp#L5119-L5150) selects Arm or RISC-V kernels.
Enabling the option does not demonstrate that repacking ran on this x86 host.
The initial series, repeats and repack diagnostic with nine CPU layers produced identical response text for the same one-slot requests.

For four slots, stock and patched runs matched on 5 of 12 measured hashes.
For eight slots they matched on 7 of 24. Throughput rose from 50.34 to 52.96 tokens/s at four slots and from 82.28 to 84.17 at eight slots.
The [main](../../../data/extended/rtx5090/q8/screen.jsonl) and [diagnostic](../../../data/extended/rtx5090/q8/diagnostics-screen.jsonl) text checks covered all 168 Q8_0 responses, including warmups, with no loop flags.

## Patch 0097 repeats on APEX

Each pair starts two fresh server processes. Pair 1 starts with the switch off. The order reverses in each following pair.
Each server runs one warmup and three measured prompts at each length. No other benchmark or download ran during the test.

The [memory samples](../../../data/extended/rtx5090/hc-memory.csv) show 1,313 MiB of process swap in warmup and up to 1,280 MiB in measured requests during the first control.
We retained pair 1 as a diagnostic and added pair 4 to get three pairs without observed swap.
For pairs 2 to 4, every measured request had zero process storage reads and all 18 paired output hashes matched.
[Guest CPU steal](../../../data/extended/rtx5090/hc-steal.csv) reached at most 0.11% during those requests.

| Pair | Prefill change at 4,096 | Prefill change at 16,384 | Decode change at 4,096 | Decode change at 16,384 |
|---|---:|---:|---:|---:|
| 2 | +1.87% | −0.32% | +2.32% | +1.98% |
| 3 | +1.48% | −0.33% | −2.47% | +0.97% |
| 4 | −0.67% | −0.33% | +0.22% | −0.45% |

The [paired medians](../../../data/extended/rtx5090/hc-pairs.csv) show a small, consistent decrease in prefill at 16,384 tokens.
The 4,096-token prefill and both decode comparisons vary in direction. Leave the switch at its default on this evidence.

```sh
bash clean-hc.sh
set -- runs/hc-repeat-*
python switch-export.py "$@" >hc-repeat.jsonl
python ../summary.py hc-repeat.jsonl >hc-summary.csv
python memory.py "$@" >hc-memory.csv
python hc-repeat.py <hc-repeat.jsonl >hc-pairs.csv
python screen.py "$@" >hc-screen.jsonl
python steal.py "$@" >hc-steal.csv
```
