# Where Basalt gained time on Qwen4-35B-A3B

On the RTX 5090, Basalt and the LocalAI API processed a single 512-token prompt at nearly the same rate. **Basalt pulled ahead on long prompts and delivered subsequent tokens faster at eight streams.** At eight streams, LocalAI returned the first token sooner for the median request.

The runs compare two complete systems. Both had all routed experts on the GPU and drafting disabled. Basalt received token IDs through its native interface. LocalAI received text through HTTP and used its patched llama.cpp backend. The weights, runtime and request handling all changed together. These measurements cannot isolate the effect of quantization.

## Long prompts

| RTX 5090, one stream | 512 prefill, tokens/s | 512 TTFT, ms | 16,384 prefill, tokens/s | 16,384 TTFT, ms |
|---|---:|---:|---:|---:|
| Basalt NVFP4 pack | 8,038 | 68 | 39,652 | 420 |
| LocalAI mixed NVFP4 GGUF | 7,947 | 82 | 15,562 | 1,160 |

Basalt stored all routed expert projections in NVFP4. The [GGUF tensor list](../data/extended/rtx5090/nvfp4/tensors.csv) shows NVFP4 gate and up projections with Q5_K down projections. These files carry different precision even within the same expert.

Basalt v0.7.3 [requires a chunk of at least 1,024 tokens](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/layout.hpp#L65) and [checks the expert formats and layout](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/experts.hpp#L98-L112) before selecting its FP4 path. The [fused implementation](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/src/models/qwen4exp/prefill/expert_fp4.cpp#L15-L32) groups tokens by expert on the GPU and quantizes activations to FP4. Longer chunks can fill more rows per expert and spread launch costs over more tokens.

That is a plausible explanation for the change with prompt length. A 512-token prompt cannot cross that threshold. Basalt logged the fused path during warmup, so the log does not identify the kernels for each measured request. Separate [llama.cpp traces](../harness/extended/rtx5090/nvfp4/README.md) also show hardware FP4 matrix multiplication during 512-token prefill in both stock and patched builds.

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
