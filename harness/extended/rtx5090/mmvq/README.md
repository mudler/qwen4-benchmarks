# MMVQ switches on the RTX 5090

Use the [RTX 5090 setup](../README.md) for the patched server build, APEX v2 weights, traces and prompts. Only the patched server is required. Run these commands from the build directory with `R` set to the absolute path of the [RTX 5090 scripts](../).

```sh
cp "$R/trace.cpp" .
bash "$R/compile-trace.sh"
bash "$R/mmvq/measure.sh" trace
bash "$R/mmvq/measure.sh" timing
python3 "$R/mmvq/counts.py" runs/mmvq-trace-* > launches.csv
python3 "$R/switch-export.py" runs/mmvq-timing-* > measurements.jsonl
python3 "$R/../summary.py" measurements.jsonl > summary.csv
python3 "$R/mmvq/compare.py" < measurements.jsonl > comparisons.csv
python3 "$R/memory.py" runs/mmvq-timing-* > memory.csv
python3 "$R/steal.py" runs/mmvq-timing-* > steal.csv
cat mmvq-*-guard.json > contention.jsonl
```

The timing runs load the same server three times per slot count with the selected switch set to 0, 1 and 0. Each prompt length has one excluded warmup followed by six measured repetitions over three distinct inputs or bursts. We match hashes by repetition and request index. Concurrent greedy outputs can differ between control processes. The controls measure how often this happens.

- [Patch 0026](https://github.com/mudler/LocalAI/blob/077f2948f49dbb8d9f506fdbba3e684d7332f082/backend/cpp/llama-cpp/patches/0026-cuda-mmvq-thor-geometry.patch) changes how CUDA divides the quantized matrix-vector product across warps and rows. We force `LLAMA_LOCALAI_MMVQ_GEOM` at one slot for 512, 4,096 and 16,384 tokens. Reduction order can change.
- [Patch 0016](https://github.com/mudler/LocalAI/blob/077f2948f49dbb8d9f506fdbba3e684d7332f082/backend/cpp/llama-cpp/patches/0016-cuda-mmvq-moe-group-small.patch) groups tokens by expert for supported matrix-vector calls. We force `LLAMA_LOCALAI_MOE_GROUP_SMALL` at four and eight slots for 512 tokens.
- [Patch 0015](https://github.com/mudler/LocalAI/blob/077f2948f49dbb8d9f506fdbba3e684d7332f082/backend/cpp/llama-cpp/patches/0015-cuda-mmq-few-start.patch) changes the matrix-matrix dispatch threshold on Thor and GB10. Its table keeps the upstream threshold for SM 120.

The separate launch traces use one 512-token burst per switch state. The trace counts include graph capture and omit graph replay. The timing runs omit the trace library. The guard samples GPU clients and CPU time from user processes outside the process tree about twice per second. It rejects a run if it sees a foreign GPU client or at least one core of concurrent CPU work. Shorter overlaps can escape detection.

## Did the switches run?

The [launch counts](../../../../data/extended/rtx5090/mmvq/launches.csv) separate startup from the client burst at the first processing-task log entry. The one-slot burst recorded 574 matrix-vector launches with one or two warps and four rows when patch 0026 was on. With it off, there were none.

For patch 0016 the four-slot burst recorded 402 grouped launches with the switch on and 480 standard launches with it off. At eight slots there were 962 grouped launches with it on and 962 standard launches with it off. The number of graph captures can change with scheduling. These counts establish which path ran. They do not measure throughput.

## Measured effects

Both forced paths reduced median decode speed relative to both controls. These tests used the same APEX v2 GGUF and the same patched server. The SHA-256 of llama-server was `d11dbe35b6c632c95da0020ede9f9f0999cf2b92e705e18ab9a0ad307a7f79be`.

| Patch | Slots | Prompt | Decode off / on / off (tokens/s) | Burst throughput off / on / off (tokens/s) | Matching controls | Matching all three |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| 0026 | 1 | 512 | 239.81 / 229.08 / 242.74 | 205.88 / 198.19 / 207.08 | 6/6 | 0/6 |
| 0026 | 1 | 4,096 | 233.71 / 218.71 / 233.62 | 140.81 / 134.82 / 140.64 | 6/6 | 0/6 |
| 0026 | 1 | 16,384 | 229.18 / 216.91 / 227.72 | 67.80 / 66.74 / 68.03 | 6/6 | 0/6 |
| 0016 | 4 | 512 | 143.90 / 125.10 / 146.15 | 443.71 / 397.21 / 450.41 | 8/24 | 5/24 |
| 0016 | 8 | 512 | 106.61 / 82.59 / 107.40 | 588.07 / 493.12 / 587.50 | 5/48 | 1/48 |

The controls agreed on every single-slot output. Enabling patch 0026 changed every measured output hash. The concurrent controls differed from each other too often to isolate the effect of patch 0016 on response text. The [comparison](../../../../data/extended/rtx5090/mmvq/comparisons.csv) includes per-request prefill and each pair of hash counts. The [summary](../../../../data/extended/rtx5090/mmvq/summary.csv) includes all ranges.

During an initial untimed trace the first guard version counted kernel threads toward the CPU limit. We excluded kernel threads and repeated the trace before starting the timing runs. The [final guard samples](../../../../data/extended/rtx5090/mmvq/contention.jsonl) show no other GPU processes.
