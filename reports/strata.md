# Native Strata token-ID replay on DGX Spark

Strata delivered **54.7 aggregate output tokens/s at one stream and 221.1 at 32 streams** on the NVIDIA GB10 (medians of three bursts). Throughput did not rise at every step: all three P8 bursts were slower than all three P4 bursts. These are native engine measurements, not HTTP serving rates or per-user decode speeds.

![Median native throughput by stream count](../charts/strata.svg)

| Streams | Output tokens per burst | Rep 0 (tok/s) | Rep 1 (tok/s) | Rep 2 (tok/s) | Median (tok/s) |
|---:|---:|---:|---:|---:|---:|
| 1 | 128 | 53.2 | 54.7 | 54.7 | 54.7 |
| 4 | 512 | 102.9 | 108.1 | 108.3 | 108.1 |
| 8 | 1,024 | 97.6 | 100.6 | 100.6 | 100.6 |
| 16 | 2,048 | 116.5 | 120.9 | 120.9 | 120.9 |
| 32 | 4,096 | 210.5 | 221.1 | 221.3 | 221.1 |

[Per-burst counts, wall times, rates and overlap checks (CSV)](../data/strata.csv). Wall time starts before the first native request is sent and ends when the final terminal response is read. It includes admission and prefill, but not model loading or the excluded warmup.

## Workload and checks

The replay used the same raw short prompts selected by the initial short-request GGUF sweep. Each prompt round-tripped through the pinned tokenizer without a chat template or added special tokens. Every measured request supplied 128 input IDs and emitted 128 output IDs. At each concurrent setting, every slot emitted its first token before any slot emitted its last, in all three bursts. All five requested cells ran; none was inferred from serialized requests.

P1 ran first with `GEN`, then P4, P8, P16 and P32 with native `BGEN` slots. Each cell started a fresh engine with a 2,048-token context, greedy sampling (temperature 0, seed 1), and no MTP or Loop. After one excluded eight-token warmup, the three measured bursts shared that engine and repeated the same prompts with session reuse enabled. They were not independent cold starts. The Q8_0 PLE table could not be locked into RAM; the engine reported reading rows from the drive. The native interface, model files and cache settings differ from the HTTP arms, so these results should not be used to rank the servers.

## Provenance

- Model: `strata-engine/Qwen4-35B-A3B-Strata` at `e41f3637798568c4e0f7844bf14c217bbbe0f69e`. Balanced `.strata`, PLE Q8_0 and tokenizer files passed their pinned SHA-256 manifests.
- Engine: `strata-q4-lite` 0.1.75.1, Linux AArch64 CUDA 13, from the Strata v0.2.28 ARM64 feed. Package SHA-256: `57c1c7feefaa930e06b3bfd9e9aab5d4b88514db6fc7cf529835d6b17e7b528a`.

## Fresh prompts at a 131,072-token sequence limit

This second run used the exact warmup and burst prompts from the cache-neutral short-request comparison, not the repeated prompts in the chart above. All 198 candidate prompts round-tripped through the pinned tokenizer to 128 IDs each, with distinct first IDs. One fresh warmup per repetition is excluded below. Rates include prefill and are aggregate output tokens per wall second.

| Streams | Rep 0 | Rep 1 | Rep 2 | Median (tok/s) |
|---:|---:|---:|---:|---:|
| 1 | 50.2 | 50.7 | 50.6 | 50.6 |
| 4 | 100.5 | 100.6 | 100.3 | 100.5 |
| 8 | 99.8 | 100.7 | 100.1 | 100.1 |
| 16 | 116.4 | 118.5 | 117.1 | 117.1 |
| 32 | — | — | — | Not launched: capacity guard |

**Context evidence.** For each completed cell, the running engine emitted `READY 131072 stop`, with the requested parallel slot count in `INFO` for P4–P16. In the [release’s batch serving code](https://github.com/Niko1221/Strata/blob/v0.2.28/engine/src/q4lite/q4_serve_batch.hpp), that same `max_ctx` bounds each slot’s prompt and generation; it is not divided by the slot count. This verifies the configured per-sequence admission limit, **not** successful ingestion of 131,072 tokens on every slot. All requests were short.

**Work evidence.** For all 87 measured requests (and 12 excluded warmups), native prefill progress reached `PP 128 128`; the prompt terminal records reported 128 input tokens and zero reused. All measured streams emitted 128 output IDs, and all slots’ decode intervals overlapped in every concurrent burst. MTP and Loop were off. This qualifies the completed rows for the short-request admission rule, not for a same-weights or same-interface speed comparison.

**Capacity and provenance.** The 8-slot mixer arena used 22,977 MiB. A separate bounded P16 job allowed 46 GiB for the arena plus 52 GiB fixed allowance and 12 GiB reserve; 113 GiB was available and the arena used 45,250 MiB. P32 was not launched: 114 GiB was available against the initial conservative 192 GiB gate. This is a preflight decision, not an engine rejection or proof of a hard limit. No smaller context was substituted. Benchmark jobs: `89b2b1ca-7c32-451f-8f8d-053bb9da7b5f` (P1–P8) and `985768bd-7edf-4c4e-9e31-f6e035f19c6b` (P16). The [CSV](../data/strata.csv) separates both runs; blank reuse counts mean not audited, not zero.

## Native MTP at 131,072: one stream

With one active request, enabling multi-token prediction (MTP) raised median wall throughput from **50.4 to 64.5 output tokens/s (+27.9%)**. It did not materially change time to the first token ID in these three pairs. All three complete 128-ID output sequences matched their draft-off counterparts exactly.

| P1 arm | Native TTFT, median (ms) | Wall output tok/s, reps 0 / 1 / 2 | Draft tokens proposed / accepted |
|---|---:|---|---:|
| Off | 121.9 | 50.4 / 50.6 / 50.4 | 0 / 0 |
| MTP, `--spec 2` | 121.2 | 66.2 / 57.0 / 64.5 | 326 / 183 |

![Median time to the first native token ID: 121.9 ms off and 121.2 ms with MTP](../charts/strata-mtp-ttft.svg)

Native TTFT runs from the client’s request-start timestamp (`SEND`) to its first emitted token ID (`T`), not to a detokenized HTTP response. Wall rate counts all 128 output IDs from request start through completion, including prefill. The [six measured requests](../data/strata-mtp.csv) exclude warmups. The draft counters are totals from the engine’s `DONE` records: 183 of 326 proposals were accepted (56.1%).

Both arms were rerun in one DGX job (`8c3ab6c8-cfb5-46c7-b9ac-8e156cd51e62`), off first, with separate engine starts, identical fresh prompts and one excluded warmup before each repetition. Both reported `READY 131072` and `loop=0`; each measured prompt evaluated 128 input IDs with zero reuse. The engine reported `spec=off` or `spec=mtp` as appropriate. The on arm used `Qwen4-35B-A3B-MTP.strata` from the same pinned revision as Balanced and PLE Q8_0 (pack SHA-256 `a88c15d27b271bb379ff03755c49bea761d5c17ec55ddb0b3ef36e1a3eebcbc2`). This tests short requests at the configured limit, not full-context prompts.

**P4, P8, P16 and P32 have no native MTP-on result.** The pinned [Strata batch implementation](https://github.com/Niko1221/Strata/blob/v0.2.28/engine/src/q4lite/q4_serve_batch.hpp) uses the single-sequence drafter only for `GEN`. Concurrent `BGEN` slots do not draft, even with the pack loaded. Serializing those requests would not test concurrent MTP.

[Mixed documents and explicit-slot admission](strata-workloads.md)
