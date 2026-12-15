# GB10 holdout for direct packing of Qwen4 expert activations

On one GB10, patch 0114 reduced time to first token in **24 of 24 single-stream pairs**. The median paired reduction was 1.86% at 4,096 tokens and 1.94% at 16,384 tokens. All 32 paired text hashes for those prompts matched, including warmups. The four-stream control took longer to return the first token in all six pairs.

This run used the same prompts and mixed weights as the [earlier pilot](gb10-direct.md) with a new build and fresh launches. The holdout tests whether the result repeated after the implementation changed. The prompts came from the same benchmark workload. The new implementation clears skipped expert rows and checks tensor layout, buffer reuse and device eligibility before it dispatches the direct kernel.

## Single-stream results

Both settings use the same standalone server and CUDA library. **Disabled** sets `LLAMA_LOCALAI_DIRECT_PACK=0`. **Default** leaves the variable unset. Each setting has four launches and three timed prompts per length per launch. The table shows medians for the two settings and the median and range of changes within pairs.

| Prompt tokens | Metric | Disabled | Default | Paired change | Paired range |
|---:|---|---:|---:|---:|---:|
| 4,096 | Prefill, tokens/s | 2,728.08 | 2,776.42 | +1.82% | +1.04 to +2.21% |
| 4,096 | First token, ms | 1,568.06 | 1,539.41 | −1.86% | −2.54 to −0.98% |
| 4,096 | Decode, tokens/s | 58.78 | 58.69 | −0.58% | −1.61 to +2.41% |
| 4,096 | Total output, tokens/s | 34.32 | 34.57 | +0.38% | −0.04 to +2.09% |
| 16,384 | Prefill, tokens/s | 2,784.11 | 2,840.28 | +1.94% | +1.72 to +2.31% |
| 16,384 | First token, ms | 6,102.71 | 5,978.68 | −1.94% | −2.57 to −1.48% |
| 16,384 | Decode, tokens/s | 57.33 | 57.39 | −0.14% | −2.04 to +1.91% |
| 16,384 | Total output, tokens/s | 15.40 | 15.62 | +1.38% | +0.91 to +2.11% |

Each launch started a new server. The order was `1a 0a 0b 1b 1c 0c 0d 1d`, where 0 means disabled and 1 means default. Each launch ran 4,096-token prompts, then 16,384-token prompts. Each length had one warmup, followed by three timed 128-token requests. Pairs use the same letter and prompt. The 12 pairs per length reuse three prompts. The ranges describe these observations on one machine.

Every timed pair improved prefill. The four launch-level median prefill changes ranged from +1.74% to +1.89% at 4,096 tokens and +1.81% to +2.20% at 16,384 tokens. Decode varied in both directions. Total output rate includes prefill. It improved in 11 of 12 pairs at 4,096 tokens and all 12 at 16,384.

### Longer generation

With 4,096 prompt tokens and 512 generated tokens, total output rate barely changed. This control disabled end-of-sequence stopping and ran in order `0a 1a 1b 0b`. Each launch had a warmup and two timed requests. All six text hashes matched across settings, including warmups.

| Metric | Disabled | Default | Paired change | Paired range |
|---|---:|---:|---:|---:|
| Prefill, tokens/s | 2,727.63 | 2,776.56 | +2.09% | +1.47 to +2.76% |
| First token, ms | 1,577.12 | 1,546.60 | −2.22% | −3.19 to −1.22% |
| Decode, tokens/s | 57.26 | 57.09 | −0.34% | −0.42 to −0.02% |
| Total output, tokens/s | 48.79 | 48.80 | +0.06% | −0.18 to +0.45% |

All four timed pairs reached the first token sooner and decoded slightly slower. Two completed faster overall.

### Earlier build comparison

Disabling a switch leaves the new CUDA code in the binary. To check for differences from the earlier build, we restored the four original CUDA sources, removed the new header and rebuilt the server. We verified which CUDA library each process loaded. Neither build had the switch set.

The order was `0a 1a 1b 0b`, with 0 for the earlier build and 1 for the candidate. Each launch used one warmup and two timed requests per length with 128 generated tokens. All 12 paired texts matched, including warmups. Each percentage below is the median of four paired changes.

| Prompt tokens | Earlier prefill, tokens/s | Candidate prefill, tokens/s | Prefill change | First-token time change | Decode change | Total rate change |
|---:|---:|---:|---:|---:|---:|---:|
| 4,096 | 2,736.34 | 2,778.56 | +1.48% | −1.81% | +0.07% | +0.89% |
| 16,384 | 2,804.90 | 2,849.21 | +1.49% | −1.69% | −0.08% | +1.31% |

All eight paired requests improved prefill and returned the first token sooner. Seven completed faster overall.

## Concurrent requests

Each stream sent a different 512-token prompt and requested 128 output tokens. The launch order was `1a 0a 0b 1b` per stream count. Each setting had six measured bursts. The first-token metric uses the median across requests within a burst. Output rates cover the entire burst. The text counts include warmups.

| Streams | Metric | Disabled | Default | Paired change | Paired range |
|---:|---|---:|---:|---:|---:|
| 4 | First token, ms | 963.60 | 980.61 | +2.09% | +1.17 to +3.01% |
| 4 | Total output, tokens/s | 118.60 | 115.61 | −1.79% | −4.32 to +2.73% |
| 8 | First token, ms | 1,995.36 | 2,005.82 | −0.18% | −1.80 to +3.60% |
| 8 | Total output, tokens/s | 152.22 | 153.67 | +0.94% | −1.27 to +1.01% |

The four-stream output hashes matched for 7 of 32 paired requests. When the setting stayed the same across launches a and b, 6 of 16 repeated exactly with the switch disabled and 4 of 16 with the default. At eight streams the two settings matched on 18 of 64 paired requests. Repeats within one setting matched on 4 of 32 with the switch disabled and 6 of 32 with the default.

At four streams the median burst output rate fell 2.68% in launch pair a and rose 1.23% in b. At eight streams it rose 1.01% and 0.92%. The scheduler can combine requests into different batches. The timed bursts had no kernel trace. They measure serving behavior with each setting and cannot identify the cause of the text differences.

## Ordered token comparisons

The streaming runs compare SHA-256 hashes of the UTF-8 completion text. A separate check sent the prompts as one array to `/completion` and compared the 128 returned token IDs per request by input index. It used seed 1 at temperatures 0 and 0.65 with end-of-sequence stopping disabled. The server could still assign an input to a different slot.

In the first check, each server had already handled the timed requests. The two temperatures gave the same counts of fully matching completions.

| Streams | Prompt tokens | Same slot, exact sequences per temperature | Different slot, exact sequences per temperature |
|---:|---:|---:|---:|
| 1 | 4,096 and 16,384 | 2/2 | No reassignment |
| 4 | 512 | 2/2 | 0/2 |
| 8 | 512 | 5/5 | 0/3 |

Across both temperatures, all 18 requests that kept their slot matched in all 2,304 token positions. All ten reassigned requests diverged. A slot match alone cannot establish equal execution order or explain what caused a difference.

### Fresh-process check

The second check sent grouped requests first in each new server process. At four and eight streams all 24 paired requests kept their slot and matched exactly, including all 1,536 greedy and 1,536 sampled token positions. These were scheduling controls. [Fresh-process traces](../data/gb10-holdout/fresh.csv) showed **zero direct packing launches** under either setting. The two settings produced identical kernel counts by name and launch dimensions within each stream count. Each four-stream process launched 1,247,304 kernels. Each eight-stream process launched 1,345,325.

The same traced processes then handled two independent bursts each. Only 3 of 8 completions matched at four streams and 2 of 16 at eight. These runs show that output can vary without the direct kernel. The published counts do not capture launch order.

## Dispatch and masked experts

The eligible graph has NVFP4 gate and up projections, SwiGLU and a Q5_K down projection. Patch 0114 writes the SwiGLU result directly into packed Q8_1 rows and reuses the expert order. It requires one integrated SM121 GPU, eight of 256 experts, dimensions of 2,048 and 512 and a microbatch of 2,044 or 2,048 tokens. Graph, precision and memory checks further restrict dispatch.

[Separate traces](../data/gb10-holdout/profile.csv) counted kernel launches from request start to first text. The counts below are per request after warmup. The warmups gave the same counts.

| Tokens | Setting | Gate and up | Separate packing | Routing | Direct packing | Skipped-row cleanup | Down |
|---:|---|---:|---:|---:|---:|---:|---:|
| 4,096 | Disabled | 78 | 78 | 156 | 0 | 0 | 78 |
| 4,096 | Default | 0 | 0 | 78 | 78 | 78 | 78 |
| 16,384 | Disabled | 312 | 312 | 624 | 0 | 0 | 312 |
| 16,384 | Default | 0 | 0 | 312 | 312 | 312 | 312 |

[Eight backend cases](../data/gb10-holdout/backend.csv) exercised both microbatch sizes with active IDs, partially masked IDs, all IDs masked and zero input with active IDs. The reference graph inserted a copy before the down projection to prevent direct packing. Both output buffers started with nonzero bytes. The test checked every output value against the reference and required zero rows for masked IDs and zero input. All eight cases passed under both settings. The default launched direct packing eight times. The disabled run launched it zero times.

## Reproduction and limits

The [replay instructions](../harness/gb10-holdout/README.md) include source and binary hashes, recorded [requests](../data/gb10-holdout/requests.csv), [ordered checks](../data/gb10-holdout/ordered.csv) and commands to recalculate the tables. The server used [LocalAI 74907abc](https://github.com/mudler/LocalAI/commit/74907abc7924d4b26ca8ee23abb9db9f955dd5e3) with [patch 0114](https://github.com/mudler/LocalAI/commit/6b8409fcc6aa1d01b2f21239bc9d9302c25f9e6a) on [llama.cpp d6affb53](https://github.com/ggml-org/llama.cpp/commit/d6affb538d63b02a8d7166b8a0ff3a1add18d522). The [WhiskyAKM mixed GGUF](https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/tree/7bf7807b760670652d8f68e5255837e0e063e46a) had SHA-256 `d909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50`.

The server used a shared 32,768-token context, FP16 key and value caches, Flash Attention, 2,048-token logical and physical batches and CPU per-layer token embeddings. Drafting, weight repacking and prompt reuse were off. Rates exclude startup, warmups, profiling and token checks. One timed eight-stream burst in the default setting recorded 256 KiB of server disk reads. The table retains that burst. No other timed burst registered a read. No server process had sampled swap use.
