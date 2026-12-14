# Where Basalt gained time on Qwen4-35B-A3B

On the RTX 5090, Basalt and the LocalAI API processed a single 512-token prompt at nearly the same rate. **Basalt pulled ahead on long prompts and delivered subsequent tokens faster at eight streams.** At eight streams, LocalAI returned the first token sooner for the median request.

The runs compare two complete systems. Both had all routed experts on the GPU and drafting disabled. Basalt received token IDs through its native interface. LocalAI received text through HTTP and used its patched llama.cpp backend. The weights, runtime and request handling all changed together. These measurements cannot isolate the effect of quantization.

## Long prompts

| RTX 5090, one stream | 512 prefill, tokens/s | 512 TTFT, ms | 16,384 prefill, tokens/s | 16,384 TTFT, ms |
|---|---:|---:|---:|---:|
| Basalt NVFP4 pack | 8,038 | 68 | 39,652 | 420 |
| LocalAI mixed NVFP4 GGUF | 7,947 | 82 | 15,562 | 1,160 |

Basalt stored all routed expert projections in NVFP4. The [GGUF tensor list](../data/extended/rtx5090/nvfp4/tensors.csv) shows NVFP4 gate and up projections with Q5_K down projections. These files carry different precision even within the same expert.

### When Basalt uses FP4

Basalt v0.7.3 [checks the expert formats](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/experts.hpp#L98-L112) and requires [at least 1,024 tokens per chunk](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/layout.hpp#L65) for FP4 expert prefill. The [flat layout](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/layout.cpp#L258-L261) also requires a chunk large enough to stream all experts. The RTX 5090 release run logged a threshold of 3,072 tokens and an automatic chunk size of 16,384. Its fused path message came during warmup.

The [flat path](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/expert_fp4.cpp#L15-L74) groups tokens by expert on the GPU. It [combines the gate and up projections with SwiGLU](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/prefill/moe_fp4.cu#L1753-L1805), then packs the BF16 intermediate activations into FP4 for the down projection. The grouped FP4 path [synchronizes with the CPU](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/routing.cpp#L69-L100) to group rows. It [packs FP32 intermediates into FP4](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/prefill/moe_fp4.cu#L1716-L1751). These differences prevent isolating the effect of fusion.

The fallback uses [quantized matrix multiplication (MMQ) with Q8_1 activations](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/expert_mmq.cpp#L17-L40).

### One Basalt build on the RTX 5090

A [separate experiment](../harness/extended/basalt-fused/README.md) recorded each layer's path for each prompt chunk. Four rounds rotated the order of four settings. Every process used the same instrumented executable, NVFP4 pack, and single-stream client.

At 16,384 tokens the default flat path processed prompts **1.15× as fast as grouped FP4** and **1.55× as fast as MMQ**. The [paired ratios](../data/extended/basalt-fused/contrasts.csv) compare prompt times for the same input within each round. The default produced different text from every alternative on all 36 retained long requests.

| Basalt setting | 512 prompt time, ms | 4,096 prompt time, ms | 16,384 prompt time, ms | 16,384 prefill, tokens/s | 16,384 TTFT, ms |
|---|---:|---:|---:|---:|---:|
| Default, flat FP4 on long prompts | 62.50 | 95.70 | 393.75 | 41,610 | 400 |
| Grouped FP4 on long prompts | 62.45 | 125.95 | 452.75 | 36,188 | 459 |
| MMQ at all lengths | 62.30 | 206.70 | 608.40 | 26,930 | 615 |
| 2,048 cap, grouped FP4 on long prompts | 62.50 | 164.60 | 688.90 | 23,783 | 695 |

The [layer records](../data/extended/basalt-fused/timings.jsonl) show MMQ in all 40 layers at 512 tokens for every setting. At 16,384 tokens, the first three settings processed one chunk each. The 2,048 cap split it into seven chunks of 2,048 rows and one of 2,047. With grouped FP4, one chunk ran 1.52× as fast as eight. Both grouped settings returned identical text on all retained requests. The cap also changed expert streaming and scratch space. Logging recorded 320 layer visits instead of 40, so the timings include extra instrumentation.

Basalt [reserves the final prompt token](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/program/serve/request_prefill.cpp#L94-L104) for the [first decode step](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/program/serve/decode_loop.hpp#L19-L22). The table follows the original benchmark and divides the full fresh prompt count by Basalt's prompt time. The [summary](../data/extended/basalt-fused/summary.csv) also gives the rate for the 16,383 rows that the prompt kernels processed.

The [release build](../data/extended/native/rtx5090-basalt-repeat.jsonl) and the instrumented default returned matching text for all 12 original inputs in every round. Only the default repeated 115 zeros on the second measured 4,096-token prompt, in all four rounds. The diagnostic added four prompts at that length and excluded the failing input across all settings. The medians use six inputs per round at 4,096 tokens and three each at 512 and 16,384. The original comparison still excludes 4,096 tokens.

### What llama.cpp ran

Stock and patched llama-server both used hardware FP4 matrix multiplication on a 512-token prompt. In [separate traces](../harness/extended/rtx5090/nvfp4/README.md#gate-fusion-and-prompt-chunks), each showed gate fusion in 39 of 178 NVFP4 matrix-matrix launches through the first token. The logs do not identify individual tensors or measure kernel time.

For a 16,384-token prompt, both standalone servers [processed seven steps of 2,048 tokens](../data/extended/rtx5090/nvfp4/chunks.csv), then 2,044 and 4 tokens. LocalAI reported a batch size of 2,048 without individual step sizes. With eight routes per token and 256 experts, a 2,048-token step averages 64 rows per expert. A 16,384-token step averages 512. The measurements do not show how evenly the model distributed those rows.

### Larger batches in the patched llama-server

Increasing the batch limits did not speed up the 16,384-token prompt on the RTX 5090. The [follow-up](../harness/extended/rtx5090/nvfp4/chunks/README.md) varied `-b` and `-ub` together in one standalone llama-server build with LocalAI's patches. Every run used the same mixed NVFP4 GGUF and one slot.

| Both limits | Tokens per step | Prefill, tokens/s | TTFT, ms | Peak GPU memory, MiB |
|---:|---|---:|---:|---:|
| 2,048 | 7 × 2,048 then 2,044 and 4 | 15,533 | 1,157 | 23,217 |
| 8,192 | 8,192 then 8,188 and 4 | 15,160 | 1,182 | 25,707 |
| 16,384 | 16,380 then 4 | 14,553 | 1,223 | 29,011 |

The [summary](../data/extended/rtx5090/nvfp4/chunks/summary.csv) gives medians over nine measured requests per setting after warmup. Peak memory is the highest sample across three process starts. The [request records](../data/extended/rtx5090/nvfp4/chunks/timings.jsonl) show a checkpoint at 16,380 tokens in every run. Even at the largest limit, the server processed the final four tokens separately.

All 36 requests reached 128 output tokens with zero cached prompt tokens. At 2,048, all nine measured outputs matched the [earlier patched run](../data/extended/rtx5090/nvfp4/requests.jsonl). At each larger size, all nine differed from the 2,048 control. This test measures the combined effect of both limits on the standalone server. It does not isolate a kernel or predict the result for other weights.

See the [Qwen4 routed expert tests](experts.md) for separate checks of expert precision, route reuse, and activation packing in patched llama-server.

## Eight simultaneous requests

Each request had 512 input tokens and generated 128 tokens. Throughput includes prompt processing. TTFT measures time to the first token. TPOT measures the mean time per subsequent token within each response.

| RTX 5090 | One stream, output tokens/s | Eight streams, total output tokens/s | Scaling | Eight streams, TTFT ms | Eight streams, TPOT ms |
|---|---:|---:|---:|---:|---:|
| Basalt NVFP4 pack | 283.73 | 819.71 | 2.89× | 507 | 5.86 |
| LocalAI mixed NVFP4 GGUF | 189.65 | 591.16 | 3.12× | 410 | 10.10 |

Basalt already led at one stream. LocalAI gained slightly more in proportion as concurrency rose. With APEX I-Balanced v2, LocalAI reached 598.43 output tokens/s at eight streams.

For each burst, divide **1,024 output tokens by elapsed seconds**. The three Basalt bursts took 1.217, 1.249 and 1.281 seconds. LocalAI took 1.737, 1.732 and 1.707 seconds with the mixed GGUF. Basalt saved enough time after the first token to finish the burst sooner despite the higher median TTFT.

The reported prompt rates of 8,325 and 1,477 tokens/s are per request. Basalt admitted prompts in sequence, spending about 62 ms per prompt. In the first burst one request got a token at 68 ms and seven waited about 525 ms. LocalAI processed overlapping prompts and returned first tokens between 373 and 446 ms. Multiplying either prompt rate by eight would misstate total prefill throughput.

Basalt documents [batched decode windows](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/docs/architecture/continuous.md) and [16-bit activations for GPU experts in decode](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/docs/precision/qwen4-35b-a3b.md#activations). The runs do not separate the contributions of batching, GPU scheduling, CUDA graphs or the interface.

## How much changes on GB10?

On GB10, eight-stream throughput differed by **5.8%**, compared with **38.7%** on the RTX 5090. Basalt reached 153.50 output tokens/s and [LocalAI with the mixed GGUF](../data/extended/gb10/nv/localai/requests.jsonl) reached 145.03. LocalAI APEX reached 139.27. With one 512-token prompt the two NVFP4 runs delivered almost the same end-to-end rate, 52.48 and 52.70 output tokens/s respectively.

The long-prompt result persisted. At 16,384 tokens, Basalt processed 7,272 prompt tokens/s and returned the first token in 2.31 seconds. LocalAI processed 2,574 prompt tokens/s and took 6.43 seconds. Both then decoded at 56.60 tokens/s.

## Evidence and limits

The [summary](../data/extended/summary.csv) uses three measured bursts per scenario after warmup. For latency it takes the median across requests within each burst, then across bursts. Check the [Basalt records](../data/extended/native/requests.jsonl), [LocalAI mixed GGUF records](../data/extended/rtx5090/nvfp4/requests.jsonl) and [LocalAI APEX records](../data/extended/rtx5090/frontend/requests.jsonl).

The [native checks](../harness/extended/native/README.md) found 115 consecutive zeros in Basalt's second measured 4,096-token response on both devices. A fresh RTX 5090 process reproduced the same output. The tables exclude that scenario. These speed tests establish no quality ranking.

[All hardware and engine tables](extended.md)
