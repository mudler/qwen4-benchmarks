# Direct packing of Qwen4 expert activations on the RTX 5090

On the newer revision, the RTX 5090 candidate improved prefill in **24 of 24 single-stream pairs**. The median paired gains were 1.79% at 4,096 tokens and 1.68% at 16,384 tokens. Eight-stream output rate fell 1.01% after extra warmups. Separate four- and eight-stream traces showed no direct packing launches. The earlier revision had no eight-stream pair free of measured disk reads. These results cover one card and one model file.

The [GB10 holdout](gb10-holdout.md) tested patch 0114 on integrated graphics. This experiment used a discrete RTX 5090 with the same [mixed WhiskyAKM GGUF](https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/tree/7bf7807b760670652d8f68e5255837e0e063e46a). We ran the comparison on [LocalAI 6b8409fc](https://github.com/mudler/LocalAI/commit/6b8409fcc6aa1d01b2f21239bc9d9302c25f9e6a) with [llama.cpp d6affb53](https://github.com/ggml-org/llama.cpp/commit/d6affb538d63b02a8d7166b8a0ff3a1add18d522), then on [LocalAI 37950c8d](https://github.com/mudler/LocalAI/commit/37950c8df08eb96e793f46e8f2a094daf1319dae) with [llama.cpp 467be7e2](https://github.com/ggml-org/llama.cpp/commit/467be7e230bcba3ba9464fd6b3e594b3c6ed1beb). Each row compares builds from the same revision.

The original device check rejects this card. The [candidate change](../harness/rtx5090-direct/selector.diff) also accepts one discrete SM120 device with 170 streaming multiprocessors when `GGML_CUDA_ENABLE_UNIFIED_MEMORY` is unset. It keeps the original graph, weight, tile and memory checks. Within each revision the builds have identical `llama-server` and `libllama` hashes and distinct CUDA library hashes. The client verified which CUDA library each server loaded.

[LocalAI 6a66a5ae](https://github.com/mudler/LocalAI/commit/6a66a5ae0a7d87079bb09bfd2f094a1677af4aa5) later shipped the same device check tested here on 6b8409fc and 37950c8d.

## Single-stream results

| LocalAI | Prompt tokens | Prefill, original → candidate in tokens/s | Paired prefill change | Faster prefill | First-token time change | Decode change | Total rate change |
|---|---:|---:|---:|---:|---:|---:|---:|
| 6b8409fc | 4,096 | 14,228.38 → 14,854.33 | +1.65% | 11/12 | −2.30% | −0.24% | +1.18% |
| 6b8409fc | 16,384 | 16,064.42 → 16,287.94 | +1.32% | 9/12 | −1.44% | +0.12% | +0.80% |
| 37950c8d | 4,096 | 14,369.46 → 14,856.26 | +1.79% | 12/12 | −2.04% | +0.36% | +0.92% |
| 37950c8d | 16,384 | 16,053.40 → 16,316.58 | +1.68% | 12/12 | −1.60% | +0.43% | +1.19% |

We started fresh servers in order `0a 1a 1b 0b 0c 1c 1d 0d`, where 0 is the original build and 1 is the candidate. Each launch served 4,096-token prompts, then 16,384-token prompts. Each length had one warmup and three measured requests with 128 generated tokens. Pairs use the same letter and prompt. The 12 pairs per length reuse three prompts.

The table reports each build's median and the median of percentage changes within pairs. Prefill uses the server prompt rate. First-token latency measures time to first text at the client. Decode measures generation after the first token. Total output rate includes prefill. Rates exclude startup, warmups, profiling and ordered checks.

### Longer generation

With 4,096 prompt tokens and 512 generated tokens, the launch order was `0c 1c 1d 0d`, with one warmup and two timed requests per launch. On 6b8409fc the median paired changes were +3.85% for prefill, −3.55% for first-token latency, −0.45% for decode and +0.36% for total output rate. On 37950c8d the corresponding changes were +2.04%, −1.38%, −0.16% and +0.51%. Three of four requests completed faster on each revision.

### Single-stream retry

On 37950c8d the candidate's first launch b recorded 1,941,504 bytes of server disk reads during the 16,384-token requests. The repeat passed and replaced both lengths in the primary comparison. Pairing the original attempts instead gives the same median prefill changes. The total output rate changes become +0.70% at 4,096 tokens and +1.31% at 16,384 tokens.

Pooling all attempts without pairing gives 12 requests per length for the original build and 15 for the candidate. The ratios of their median rates give prefill gains of 3.32% and 1.65% and total rate gains of 0.63% and 1.36%. This calculation gives the retried candidate launch extra weight.

## Concurrent requests

Each stream sent a different 512-token prompt and requested 128 output tokens. The launch order was `1a 0a 0b 1b` per stream count, with three measured bursts per launch. The first-token metric uses the median across requests within each burst.

| LocalAI | Streams | Clean burst pairs | Original output, tokens/s | Candidate output, tokens/s | Paired output rate change | First-token time change |
|---|---:|---:|---:|---:|---:|---:|
| 6b8409fc | 4 | 6/6 | 405.94 | 403.47 | +0.08% | −0.50% |
| 6b8409fc | 8 | 0/6 | — | — | — | — |
| 37950c8d | 4 | 6/6 | 407.69 | 406.37 | +0.17% | +0.65% |
| 37950c8d | 8 | 6/6 | 502.13 | 497.81 | −1.01% | +0.07% |

The percentage columns summarize changes within matching pairs. The ratio of the two column medians can have the opposite sign, as it does at four streams.

### Disk reads at eight streams

For 6b8409fc, every launch at eight streams read from disk during at least one measured burst and was retried. The two clean retries belonged to different launch pairs. **No pair passed the disk-read checks on both sides.**

All 12 pairs of bursts matched by launch, attempt number and repetition still had the requested input and output lengths. Including the bursts with reads, the median paired output rate changed by −0.58% (range −2.35% to +5.57%) and first-token time by +1.53%. Using only the six pairs from the final attempts gave the same two medians. Across all timed bursts, the server recorded 27,410,432 bytes read in the original build and 12,369,920 bytes in the candidate.

The unpaired median across all 12 timed bursts per build was 501.41 tokens/s for the original build and 506.39 for the candidate (+0.99%). Including every warmup as well gives 16 pairs and a median paired change of −0.08%. These observations do not support a consistent speed gain.

On 37950c8d, each eight-stream launch replayed the three timed prompt sets before the standard warmup. These additional bursts recorded **14,479,360 bytes of server disk reads in the candidate and zero in the original**. The timed bursts recorded none in either build. The candidate improved output rate in two of six timed pairs, with changes from −3.57% to +1.65%. Across all 14 pairs including every warmup, the median change was −0.83% for output rate and +1.68% for first-token latency. The different warmup schedules prevent a direct comparison between revisions.

## Eight streams with the same binary

For a [separate run](../data/rtx5090-direct/isolate) on 37950c8d we used the candidate binary in both modes. Mode 0 set `LLAMA_LOCALAI_DIRECT_PACK=0`. Mode 1 left it unset. We chose the launch order before the run, with each mode going first three times. Each launch served seven warmups and six measured bursts. The bursts reuse three prompt sets, so they share both inputs and server state within a launch.

All 36 timed pairs passed the resource checks. Median output rates were 504.84 tokens/s with direct packing disabled and 503.67 at the default setting. The median paired change was **+0.06%** (19 of 36 faster, range −2.06% to +2.03%). The paired median changed by +0.01% for decode and −0.15% for first-token latency. The median output rate changes for launch pairs a through f were +0.29%, +0.23%, +0.37%, −0.44%, −0.03% and −0.63%.

The extra warmups recorded 1,990,656 bytes of disk reads in mode 0 and 995,328 in mode 1. Including all seven warmups per launch gives 78 burst pairs and the same +0.06% median output rate change. The timed bursts recorded no disk reads.

To check dispatch we profiled separate launches of each mode with four and eight streams. CUPTI recorded **zero direct packing launches** and zero skipped-row cleanup launches in the enabled processes. We counted 663 routing launches at four streams and 4,290 at eight. The largest Q8_1 packing grids had 16,256 and 16,128 blocks on the x axis, respectively. A qualifying batch of 2,044 or 2,048 tokens with eight experts per token would use 16,352 or 16,384 rows.

The disabled processes also launched neither kernel. The enabled four-stream profile recorded 1,583,904 KiB of peak server swap and 16,338,944 bytes of disk reads after warmup. The enabled eight-stream profile recorded 1,564,672 bytes of disk reads after warmup. The two disabled profiles recorded no swap or reads after warmup. These profiles cover a different run from the earlier comparison between builds. They provide no evidence that direct packing caused the eight-stream slowdown. We excluded all profiled requests from the timing results.

## Output checks

For the two comparisons between builds, we checked the SHA-256 hashes of the UTF-8 completion text. The counts include each standard warmup and exclude the extra warmups.

| LocalAI | Single stream, 128 generated | Single stream, 512 generated | Four streams | Eight streams |
|---|---:|---:|---:|---:|
| 6b8409fc | 32/32 | 6/6 | 10/32 | 11/64 |
| 37950c8d | 32/32 | 6/6 | 8/32 | 15/64 |

These counts use the final attempts even when disk reads excluded a launch from the primary timing comparison. The concurrent requests can arrive in different orders. Output also changed between launches of the same build. On 6b8409fc, four-stream repeats matched on 6/16 requests in the original build and 3/16 in the candidate. At eight streams the counts were 5/32 and 1/32. On 37950c8d they were 5/16 and 4/16 at four streams and 5/32 and 2/32 at eight.

In separate ordered checks, the client sent prompts as one array to `/completion` before the streaming runs in launches a and b. It compared all 128 generated token IDs by input index at temperatures 0 and 0.65 with seed 1. Slot assignments can vary independently of the input order.

On 6b8409fc, all 56 paired requests kept their slot and matched on all 7,168 token positions. The same counts held on 37950c8d. These ordered calls exercised a different request pattern from the independent streaming bursts.

In the separate eight-stream test with one binary, all 32 ordered pairs matched on all 4,096 token positions and kept the same slot assignments. Independent streaming matched on 52 of 336 text hashes across modes, including the standard warmup. Between launches a and b, text matched on 12 of 56 requests in mode 0 and 6 of 56 in mode 1.

## Dispatch and limits

The gate and up projections use NVFP4 weights and apply SwiGLU. The direct kernel packs that result into Q8_1 rows and reuses the expert order for the Q5_K down projection. It requires a microbatch of 2,044 or 2,048 tokens with eight of 256 experts, input width 2,048 and hidden width 512.

Separate single-stream CUPTI traces on 6b8409fc confirmed 78 direct packing launches at 4,096 tokens and 312 at 16,384 tokens per request. The original build launched none. Each direct launch removed one packing kernel and one routing kernel and added a skipped-row cleanup kernel. The Q5_K down projection still ran 78 and 312 times. The traces on 37950c8d gave the same counts. The single-stream traces do not establish which batches qualified during the unprofiled concurrent runs.

The backend tests compare the candidate graph with a reference graph that inserts a copy before the down projection. They cover both microbatch sizes with active IDs, partial masks, all IDs masked and zero inputs with active IDs. Both output buffers start with nonzero bytes. The tests compare every output value and require zero rows for masked IDs and zero input.

All eight cases passed with direct packing disabled and enabled in the candidate build. The traces confirmed eight direct packing launches at the default setting and none with `LLAMA_LOCALAI_DIRECT_PACK=0`.

## Reproduction

The [replay instructions](../harness/rtx5090-direct/README.md) include source checks, build commands, a workload manifest and a script to recompute the measurements. The server used a shared 32,768-token context, FP16 key and value caches, Flash Attention, 2,048-token logical and physical batches and CPU per-layer token embeddings. It ran with `-lm none -lzm off`. The client disabled prompt reuse, set seed 1, ignored end-of-sequence tokens and used greedy sampling for the timed requests.

The [first dataset](../data/rtx5090-direct/6b8409fc) and [second dataset](../data/rtx5090-direct/37950c8d) keep the timings, ordered checks, kernel counts and resource counters separate. Primary rates require no competing GPU jobs, less than one core of observed competing CPU use, no sampled server swap and zero server disk-read bytes across measured bursts. The first baseline profiling attempt on 6b8409fc recorded swap and disk reads. The repeat passed. All profiling runs stay out of performance comparisons.
