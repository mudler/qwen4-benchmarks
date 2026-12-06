# Qwen4: when the requests no longer fit in the KV cache

The clearest control is the same burst of 32 four-thousand-token prompts at two pool sizes. At 139,264 KV cells, all three arms produced the full 256-token answer for every request. At 100,096 cells, LocalAI with paging and preemption enabled still reached the cap on 96 of 96 tasks across three repetitions. LocalAI with both disabled did so on 6; stock llama.cpp did so on none. **These are capacity counts, not a throughput comparison:** the arms did not produce equal work.

| Cell | Slots | Actual KV cells | Output cap | Stock llama.cpp | LocalAI off | LocalAI on + preemption |
|---|---:|---:|---:|---:|---:|---:|
| 4k-fit-P1 | 1 | 4,352 | 256 | 3/3 | 3/3 | 3/3 |
| 4k-fit-P16 | 16 | 69,632 | 256 | 48/48 | 48/48 | 48/48 |
| 4k-fit-P32 | 32 | 139,264 | 256 | 96/96 | 96/96 | 96/96 |
| 4k-pressure-P32 | 32 | 100,096 | 256 | 0/96 | 6/96 | 96/96 |
| overload-100k | 16 | 100,096 | 1,024 | 0/96 | 0/96 | 96/96 |
| recovery-16k | 16 | 16,384 | 768 | 0/48 | 12/48 | 48/48 |

Numerators are distinct backend tasks counted at the requested output cap, not HTTP successes or stream chunks. Denominators are measured requests offered, excluding warm-up and probes. Each of the three repetitions gave the same at-cap counts. On overload, for example, all 96 LocalAI-off streams ended normally, but none reached 1,024 tokens. See the [54 per-repetition records](../data/paged-counts.csv) for terminal, partial, rejection and error counts.

![Backend tasks reaching the output cap across three repetitions. The first two pressure cells offered 96 requests per arm; recovery offered 48.](../charts/paged-capacity.svg)

## What the backend recorded

The enabled arm logged **3 preemptions and 3 resumes per overload repetition**, and **4 of each per recovery repetition**. It logged neither event in the 4K pressure bursts. Thus the results compare configurations, not the isolated effect of preemption. All 18 short post-drain probes succeeded (two probe-bearing cells × three arms × three reps). A successful probe demonstrates availability after drain; it does not establish that an interrupted request resumed.

## Scope and controls

One DGX Spark (NVIDIA GB10), the same Qwen4-35B-A3B APEX-I-Balanced GGUF, the same raw request bodies across arms, speculation off, no request retries. Each arm started fresh per cell. Arm order rotated across three leased repetitions. Runtime logs confirmed unified KV, slot count, actual pool, batch/microbatch 2,048 and full 42/42 GPU layer offload on all 54 runs. A nominal 100,000-token pool rounded to 100,096 cells; this is one shared pool, not that many cells per slot. Both LocalAI arms used prefill budget zero. The recovery burst offered 16 requests; overload offered 32 into 16 slots. These tests are distinct from a short 64-request queue behind eight slots.

The [35-cell coverage map](../data/paged-coverage.csv) distinguishes these six direct Qwen4 replays from prior LocalAI/stock evidence at other pool sizes and from cells not measured on those arms. It is not a claim that Qwen4 and Ornith have the same tokenization, nor a coverage inventory for native engines. Blank event/probe fields mean not applicable or not scored, not zero.
