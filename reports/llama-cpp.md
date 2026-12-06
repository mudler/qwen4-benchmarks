# Stock llama.cpp on DGX Spark

Stock cleared the 64-request backlog in 50.60 seconds with eight slots. During mixed load it started the 32K document in 14.87 seconds, but the worst pause in the ongoing chats rose from 216 ms to 989 ms.

## Short requests: repeated prompts

One Spark, the Qwen4 APEX-I-Balanced GGUF, and 128 output tokens per completed request. Rates include prompt processing. Each row is the median of three warm bursts.

| Active requests | Aggregate output (tok/s) | Time to first text (ms) |
|---:|---:|---:|
| 1 | 54.3 | 161 |
| 4 | 125.4 | 500 |
| 8 | 159.7 | 1,030 |
| 16 | 198.8 | 1,986 |
| 32 | 229.4 | 4,026 |

Stock did not run the later fresh-prompt sweeps. This table uses repeated prompts, not the fresh inputs in the Ollama and LocalAI profiles. The executable checksum is known; its source commit is not.

With one active user, native MTP improved decode from 58.8 to 64.5 tok/s, but the text differed from draft-off in all three repetitions of the test prompt. Stock continued drafting under load. In the separate rotated drafting experiment, enabling MTP reduced aggregate output at 32 users from 248.2 to 189.2 tok/s. An isolated 65,536-token prompt took 28.82 seconds to first text.

![Stock llama.cpp workload comparison](../charts/workloads-overload.svg)

[Scaling and cache controls](scaling.md) · [Per-burst CSV](../data/scaling-bursts.csv) · [Build and timing definitions](method.md)

[Drafting and output checks](drafting.md) · [Queue, long-prompt, and mixed-load measurements](workloads.md)
