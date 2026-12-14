# Qwen4-35B-A3B CUDA tests, December 14, 2026

[Measurements](../data/cuda-dec14/measurements.csv) · [Reproduction and revisions](../harness/cuda-dec14/README.md) · [Earlier comparisons](../README.md)

On an RTX 5090, fitting Q8_0 experts in memory raised warm throughput at eight streams from 44–55 to 246–247 tokens/s with automatic drafting. The first request at one stream took about six seconds longer to reach the first token. With APEX weights, pausing automatic drafting for a short eight-stream burst helped the last requests finish sooner. On an A100, the faster gated delta net kernel changed greedy output.

Each section compares runs within one experiment. The weights, server, prompt lengths and timing boundaries differ. Keep these runs separate from the earlier engine comparisons.

## Q8_0 on an RTX 5090

LocalAI can map the large per-layer embedding table from the model file. Patch 0110 accounts for that mapping when deciding whether to keep experts in RAM or stream them from disk. Patch 0111 lets this placement take priority when LocalAI detects the embedded multi-token prediction (MTP) head automatically. A user who selects MTP explicitly keeps it.

The table reports **complete burst tokens/s** through the LocalAI API. Each stream has 512 input and 128 generated tokens. Each entry is the median of three warm bursts on a fresh process with a 32,768-token shared context. Two entries in a cell give separate launches. The drafting-off and automatic comparisons use different API builds. Each comparison holds its API build fixed.

| Draft setting | Streams | Earlier backend | Updated backend | Warm first token, updated (ms) |
|---|---:|---:|---:|---:|
| Off · 0110 | 1 | 20.53 / 22.99 | 79.27 / 82.65 | 804 / 788 |
| Off · 0110 | 4 | — | 193.76 | 1,045 |
| Off · 0110 | 8 | 90.84 / 91.43 | 253.07 / 245.43 | 1,679 / 1,599 |
| Automatic · 0110 and 0111 | 1 | 42.19 / 37.75 | 80.45 / 80.49 | 828 / 792 |
| Automatic · 0110 and 0111 | 4 | — | 211.08 | 1,023 |
| Automatic · 0110 and 0111 | 8 | 44.41 / 54.50 | 246.73 / 246.17 | 1,732 / 1,717 |

**Load time matters.** With automatic settings at one stream, first-token latency including model load rose from 30.79 / 30.86 to 36.64 / 37.66 seconds. Warm latency fell from 1,456 / 1,486 to 828 / 792 ms. Cold means a new process. The OS file cache was left intact. A single 16,384-token check with the updated backend took 56.27 seconds including load, then 12.61 seconds warm. It had no paired control.

The standard eight-stream prompts share a body and differ in their labels. With eight different bodies, drafting off gave 53.38 → 136.99 tokens/s and first-token latency fell from 10.66 to 4.69 seconds. Automatic settings gave 133.97 tokens/s on the new backend alone.

**Explicit and minimal configurations.** In one cold request with only the model name, backend and file, automatic placement decoded at 138.43 tokens/s after the first token. With an explicit `spec_type:draft-mtp` in the 32K configuration, the server proposed 54 tokens and accepted 40. These checks use different settings and have no warm repetitions.

**Output checks.** At eight streams, 5 of 24 responses repeated across launches within each automatic backend. Only 3 of 24 matched across backends. On fixed prefixes, the new placement and a forced CUDA reference chose the same next token at all 512 positions across four 508 + 4 token prompt splits. Scores differed on two splits, with maximum KL divergence 0.002264. Holding prefixes fixed removes scheduling differences from that check.

## Short APEX bursts on an RTX 5090

Patch 0112 can pause automatic MTP when eight short greedy requests start together. The measured device has 170 streaming multiprocessors. The model uses APEX I-Balanced v2. Each stream requests 512 input and 128 generated tokens. These are warm LocalAI API bursts with the same launch and repetition counts as above. The off control ran once on the earlier backend.

| Streams | Prompt bodies | Earlier auto (tok/s) | Updated auto (tok/s) | Drafting off (tok/s) |
|---|---|---:|---:|---:|
| 1 | Standard | 265 / 264 | 258 / 258 | 207 |
| 4 | Shared | 449 / 434 | 452 / 449 | 457 |
| 8 | Shared | 487 / 515 | 579 / 574 | 612 |
| 8 | Different | 475 / 464 | 566 / 560 | 598 |

At eight streams with a shared body, the time from the first request finishing to the last fell from 420 / 384 to 9.9 / 9.7 ms. Drafting stayed active at one and four streams. A later one-stream control gave 262 tokens/s. The pause did not trigger with explicit MTP, explicit fast sampling off or log probabilities. Mixed workloads resumed drafting.

In a fixed-prefix replay, all 800 selected IDs and their 8,192-element hidden states matched. The three one-stream responses also matched across configurations. Independent eight-stream bursts gave different text across launches. The earlier backend reproduced 9/24 shared-body and 6/24 varied responses. The updated backend reproduced 5/24 and 3/24.

## Greedy token selection

Patch 0108 selects eligible greedy tokens on the GPU and transfers the IDs to the CPU. The RTX 5090 test used **mixed NVFP4 GGUF**, a standalone patched llama-server and a 32,768-token context. Each cell gives the median of six warm bursts across two process starts, with 512 prompt and 128 output tokens per stream. Automatic mode uses `--spec-auto`. The decode window starts with the earliest first text and ends with the latest last text. Burst throughput includes the prompt.

| Streams | Drafting | Decode window (tok/s) | Burst (tok/s) | First token (ms) |
|---|---|---:|---:|---:|
| 4 | Off | 547.71 → 585.47 | 427.10 → 448.89 | 276.32 → 271.69 |
| 4 | Automatic | 544.49 → 588.21 | 424.23 → 444.48 | 274.50 → 277.28 |
| 8 | Off | 795.97 → 869.84 | 567.69 → 604.17 | 557.62 → 558.87 |
| 8 | Automatic | 796.67 → 870.53 | 566.09 → 613.33 | 560.06 → 554.40 |

Fixed-order batches matched the earlier build and stock llama.cpp across 3,072 greedy and 576 seeded tokens per mode. Concurrent text varied even on the same build. Five attempts failed resource checks and were retried. The CSV includes the stock reference separately.

On an **A100 SXM4 40 GB**, the APEX test used 128 input and 96 output tokens per stream, eight slots and 8,192 context tokens. Across six paired bursts, complete throughput rose 3.50% at four streams and 4.34% at eight. Per-stream decode rose 5.57% and 10.14%. Prompt throughput fell 1.13% and 2.62%. With the same prior request history, 3,456 ordered IDs matched. Different slot assignments changed output.

## Prompt processing with APEX I-Balanced v2

Patch 0109 fuses the state update and convolution during prompt processing. Each measurement uses one active stream and 128 greedy output tokens. Rates are **median paired percent changes** from the disabled path. The A100 release comparison enabled both 0108 and 0109. The one-stream test bypasses 0108. The 128-token concurrent test above falls outside the eligible 0109 prompt sizes.

| GPU and server | Pairs per length | Prompt lengths | Prefill | Decode |
|---|---:|---|---|---|
| GB10 · llama-server | 12 | 4,096 / 16,384 | +4.16% / +3.83% | −0.23% / +0.15% |
| RTX 5090 · LocalAI API | 9 | 4,096 / 16,384 | +2.58% / +3.13% | +0.15% / −0.12% |
| Thor · llama-server with dispatch logging | 12 | 4,096 / 16,384 | +2.23% / +2.19% | −0.08% / −0.05% |
| A100 · llama-server | 4 | 2,048 / 4,096 | +1.34% / +1.23% | −0.11% / −0.05% |

At 16,384 tokens on GB10, median first-token latency fell from 6,908 to 6,643 ms. The two modes matched 36/36 response hashes on each of GB10 and Thor including warmups, 27/27 timed hashes on the RTX 5090 including 512-token controls, and 1,152/1,152 output IDs on the A100 including seeded sampling. The Thor release build passed 25/25 operator cases in each mode. Its timing row comes from the instrumented build.

### A100 gated delta net

Patch 0107 uses tensor cores for eligible gated delta net operations. In a separate instrumented test with four paired prompts per length, prefill improved 11.06% at 4,096 tokens and 14.02% at 16,384. Decode changed by −0.30% and −0.94%. **Greedy text can change.** Two of four shorter outputs matched, and none of four longer outputs matched.

Both modes passed 102/102 operator checks. On 16,384 fixed reference positions, 765 top choices changed. Perplexity moved from 1.824824 to 1.822791. The paired 95% interval for the relative change was −0.377% to +0.166%. Both modes scored 15/32 on newline-delimited answers and 41/44 on quoted JSON answers. These small tests cannot establish general quality equivalence. Set `localai_gdn_mma:false` to retain the recurrent path.
