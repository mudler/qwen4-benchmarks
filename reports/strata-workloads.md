# Native Strata workload replay on DGX Spark

All eight incumbent chats continued emitting token IDs during document prefill in every mixed repetition. Progress was slower with the larger document: median chat time per output token was **68.8 ms** with chats alone, **89.6 ms** with the 8,002-ID document and **144.5 ms** with the 32,768-ID document (medians of the three per-repetition medians).

![Accepted and rejected requests across three repetitions. Chats only: 24/0; each mixed workload: 27/0; 64 arrivals targeting eight slots: 24/168.](../charts/strata-workloads-status.svg)

## Per-repetition results

Times are milliseconds. Chat and short-request columns give medians among **accepted** requests in that repetition; document columns describe the single document. Native TTFT is time from command send to the first token ID. TPOT is elapsed time between the first and last ID divided by the number of intervening token intervals. It is not a worst-case stall measurement.

| Workload | Rep | Completed at cap / offered | Rejected | Chat or short TTFT / TPOT | Document TTFT / TPOT |
|---|---:|---:|---:|---:|---:|
| Chats only | 0 | 8/8 | 0 | 115.6 / 71.5 | — / — |
| Chats only | 1 | 8/8 | 0 | 110.4 / 67.5 | — / — |
| Chats only | 2 | 8/8 | 0 | 111.7 / 68.8 | — / — |
| Chats + 8,002-ID doc | 0 | 9/9 | 0 | 122.0 / 88.8 | 5328.7 / 80.4 |
| Chats + 8,002-ID doc | 1 | 9/9 | 0 | 108.7 / 90.3 | 5312.5 / 82.1 |
| Chats + 8,002-ID doc | 2 | 9/9 | 0 | 122.1 / 89.6 | 5373.9 / 83.0 |
| Chats + 32,768-ID doc | 0 | 9/9 | 0 | 110.3 / 144.5 | 21513.8 / 82.9 |
| Chats + 32,768-ID doc | 1 | 9/9 | 0 | 118.6 / 148.0 | 21707.5 / 86.0 |
| Chats + 32,768-ID doc | 2 | 9/9 | 0 | 111.4 / 144.5 | 21687.3 / 82.8 |
| 64 arrivals / 8 slots | 0 | 8/64 | 56 | 662.2 / 80.0 | — / — |
| 64 arrivals / 8 slots | 1 | 8/64 | 56 | 669.6 / 78.4 | — / — |
| 64 arrivals / 8 slots | 2 | 8/64 | 56 | 666.5 / 78.0 | — / — |

[Per-repetition data and overlap counts](../data/strata-workloads.csv). All 102 accepted requests reached their output cap; none was partial. Rejected requests have no token latency.

## What the engine admitted

**Mixed workload.** Eight 64-ID chats requesting 256 output IDs arrived 200 ms apart on 16 slots. A document requesting 32 output IDs arrived at three seconds; the chats-only control omitted the document. In all six mixed runs every chat had emitted an ID before the document was sent and emitted another between the document’s first and last native prefill progress events. This establishes interleaved progress, not simultaneous kernel execution.

**64 arrivals, eight slots.** All 64 short commands (128 IDs in, cap 128 out) were scheduled at time zero with explicit slot IDs cycling from 0 to 7. In each repetition eight completed and 56 returned `ERR BGEN: no such free slot`. This measures refusal at an occupied slot, **not backend queue wait or drain time**. No rejected request was retried. Shared-pool pressure and recovery were not tested: equivalent native pool and preemption semantics have not been established.

**Run checks.** Each cell started a fresh pinned Strata v0.2.28 ARM64 engine on NVIDIA GB10 with Balanced weights and Q8_0 PLE. An untimed warmup preceded each replay. `READY 131072` and `INFO` confirmed the configured sequence limit, slot count, and MTP and Loop off. Admission records matched the native input lengths and reported zero reused IDs; terminal records matched the emitted ID counts. These are native protocol timings, not HTTP latencies. Evidence: `strata-paged-fixed.nopexa`, DGX job `31998326-7db5-4f95-a9c6-e987d79a6325`.
