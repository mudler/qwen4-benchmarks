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
