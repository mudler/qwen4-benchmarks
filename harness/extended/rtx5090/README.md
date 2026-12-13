# RTX 5090 tests

The stock and patched backend tests use llama-server at [87fc32a](https://github.com/ggml-org/llama.cpp/commit/87fc32a540247fdf74e0f34ed534b6790ed2501b).
The patched build adds the [LocalAI patch series](https://github.com/mudler/LocalAI/tree/077f2948f49dbb8d9f506fdbba3e684d7332f082/backend/cpp/llama-cpp/patches).
The separate localai rows below include the HTTP API and gRPC server.

The test machine has an RTX 5090 (32 GiB), 14 virtual CPUs and 23 GiB of host RAM.
The build uses CUDA 13.2, SM 120, CMake 4.5.1 and Ninja 1.13.2.
The driver version is 620.70.06.

Copy this directory into an empty working directory. Generate the workload there with [workload.py](../workload.py).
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
