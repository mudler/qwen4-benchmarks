# Stock llama.cpp on DGX Spark

Stock cleared the 64-request backlog in 50.60 seconds with eight slots. During mixed load it started the 32K document in 14.87 seconds, but the worst pause in the ongoing chats rose from 216 ms to 989 ms.

## Short requests: fresh prompts

Each burst followed a separate warm-up in the same loaded server. All 183 measured requests evaluated 128 fresh tokens and generated 128, with zero cached tokens in the response timings. The server reported unified KV, the requested slot count, and a 131,072-token limit in every slot. Those slots share one context budget; these short requests did not fill it.

| Active requests | Aggregate output (tok/s) | First text (ms) | Decode per user (tok/s) |
|---:|---:|---:|---:|
| 1 | 54.09 | 176.34 | 58.07 |
| 4 | 129.96 | 417.53 | 36.10 |
| 8 | 174.19 | 708.70 | 24.61 |
| 16 | 214.86 | 1381.10 | 15.51 |
| 32 | 258.37 | 2536.49 | 9.58 |

Medians of three warm bursts per row. Stock requested GPU offload for all layers. The server was awake and loaded the model once per repetition; the retained diagnostics do not identify per-layer device placement. Model residency across warm-up and measurement is verified, full GPU-layer residency is not.

## Short requests: repeated prompts

One Spark, the Qwen4 APEX-I-Balanced GGUF, and 128 output tokens per completed request. Rates include prompt processing. Each row is the median of three warm bursts.

| Active requests | Aggregate output (tok/s) | Time to first text (ms) |
|---:|---:|---:|
| 1 | 54.3 | 161 |
| 4 | 125.4 | 500 |
| 8 | 159.7 | 1,030 |
| 16 | 198.8 | 1,986 |
| 32 | 229.4 | 4,026 |

This original sweep used repeated prompts; it is not the fresh-input comparison above. The executable checksum is known; its source commit is not.

With one active user, native MTP improved decode from 58.8 to 64.5 tok/s, but the text differed from draft-off in all three repetitions of the test prompt. Stock continued drafting under load. In the separate rotated drafting experiment, enabling MTP reduced aggregate output at 32 users from 248.2 to 189.2 tok/s. An isolated 65,536-token prompt took 28.82 seconds to first text.

![Stock llama.cpp workload comparison](../charts/workloads-overload.svg)

[Scaling and cache controls](scaling.md) · [Per-burst CSV](../data/scaling-bursts.csv) · [Build and timing definitions](method.md)

[Drafting and output checks](drafting.md) · [Queue, long-prompt, and mixed-load measurements](workloads.md)
