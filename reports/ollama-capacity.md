# Ollama fixed-slot capacity on DGX Spark

A 4,096-token prompt fit a 4,352-token slot but not a 3,328-token slot: at P32 the former admitted 96/96 requests, while the latter rejected 96/96 before any backend prompt evaluation. Both used the same offered prompts. Ollama allocates fixed slots, not the shared pool in the [paged capacity experiment](paged-capacity.md). These are admission and completion counts, **not throughput or evidence of equivalent preemption**.

| Cell (three reps) | Requested → effective tokens/slot | Actual slots × effective slot = total cells | Full input + cap / offered | Early terminal / partial / reject | Release `truncated=1` |
|---|---:|---:|---:|---:|---:|
| 4k-fit-P1 | 4,352 → 4,352 | 1 × 4,352 = 4,352 | 3/3 | 0 / 0 / 0 | 3 |
| 4k-fit-P16 | 4,352 → 4,352 | 16 × 4,352 = 69,632 | 40/48 | 7 / 1 / 0 | 40 |
| 4k-fit-P32 | 4,352 → 4,352 | 32 × 4,352 = 139,264 | 87/96 | 8 / 1 / 0 | 87 |
| 4k-pressure-P32 | 3,128 → 3,328 | 32 × 3,328 = 106,496 | 0/96 | 0 / 0 / 96 | — |
| overload-100k | 6,256 → 6,400 | 16 × 6,400 = 102,400 | 0/96 | 1 / 95 / 0 | 0 |
| recovery-16k | 1,024 → 1,024 | 16 × 1,024 = 16,384 | 0/48 | 0 / 0 / 48 | — |

**What the numerator means.** A terminal `eval_count` at the output cap is not enough: the terminal prompt count, less any cached tokens, must equal the exact offered Qwen input. Task timing lines independently confirm both counts in the same backend task. Here every output-cap completion passed both checks; there were **zero cap-only completions**. At the fit boundary the runner nevertheless marked every full-length release `truncated=1`: the task evaluated all 4,096 input tokens and generated 256, but this is not evidence that the runner never hit its context boundary. No prompts were shortened by the harness. No timeouts or retries occurred.

**Pressure and recovery.** Both nominal 100k cells requested 100,096 total cells to match the reference runner’s rounded shared budget. Ollama rounded each fixed partition separately, giving the different actual totals above. Pressure and recovery received HTTP 400 for overlength inputs (4,096 and 1,504–1,505 tokens respectively), with no measured backend tasks. On overload the sampler saw the full 6,004–6,005 tokens for all 96 admitted tasks. Of those, 95 produced partial text then hit Ollama’s token-repeat limit without terminal usage; the remaining task evaluated 6,005 input tokens and returned 251 of the requested 1,024 output tokens. Missing exact evaluation/output counts on partials are **unknown**, not zero. The recovery output cap was 768.

**Probes.** Each overload and recovery rep sent the canonical four-token prompt after drain. All six probes evaluated four tokens and returned the requested eight. Drain to probe completion was 2.90–2.98 s after overload and 1.36–1.61 s after recovery (includes harness bookkeeping). This verifies availability after drain, not resumption of rejected or partial requests.

**Controls and reuse.** The protocol manifest was verified against `READY`. Each cell used canonical trace bytes and arrival times, seed 1, raw generation, no shift or truncation requested, speculation off, and `num_batch=2048`. All six logged the requested slot count, non-unified KV and 42/42 layers offloaded; layer count is not a claim that all model buffers reside on GPU. Ollama does not implement the reference request’s `ignore_eos` or shared-pool admission semantics. The nine fit replays were reused only after checking trace bytes, individual saved requests and scheduled offsets, caps, warmup, Qwen counts, Ollama binary and exact imported model identity. No fit trace specifies a probe. No 131,072-context results were substituted.

[Per-rep counts and layouts](../data/ollama-capacity-cells.csv) · [Request and probe evidence](../data/ollama-capacity-requests.csv) · [Backend task input, timing and truncation](../data/ollama-capacity-tasks.csv). Task IDs are runner-local, not a purported mapping to concurrent HTTP request IDs. Request-level zero evaluated tokens on pre-admission rejects is inferred from rejection and absence of backend tasks; blanks on partial streams denote missing terminal evidence.

Ollama v0.40.21, APEX GGUF SHA-256 `2442fe554c3f0a09dcdb39c84f1d8013623206ed5cd9c617480706be59650792`. New run `ollama-capacity.G9V35h`, job `82c7d00f-5235-4626-9ee2-811a14feab91`; fit source `ollama-workloads.CmbFfU`. Three repetitions per cell, excluding warmup and probes from the table. Both job and controller exited zero and the lease was released; zero exit denotes a collected replay, not a qualified speed result.
