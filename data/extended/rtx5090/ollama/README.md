# RTX 5090 Ollama measurements

[Ollama 0.40.21](https://github.com/ollama/ollama/releases/tag/v0.40.21) uses the [same APEX I-Balanced v2 weights as GB10](../../gb10/README.md).
The Linux AMD64 binary has SHA-256 `0b879e7ffffde8e814fd588c0699a3f0eca4bbc5d7dc86f8c80026c70e79997f`.

## APEX I-Balanced v2

The launch requests flash attention, FP16 KV and one, four or eight streams.
The server logs show 32,768 context tokens per stream, separate KV caches and a batch and microbatch size of 2,048.
The runner offloads all 42 layers. It reads the 10,986 MiB per-layer embedding tensor on demand.
GPU memory samples peaked at 26,347 MiB for one stream, 29,035 MiB for four and 31,407 MiB for eight.
The test did not measure disk reads for this runner. Lazy reads can include storage access.

The [excluded records](invalidated.jsonl) cover the initial 16,384-token requests.
Each reused 2,048 prompt tokens after the 4,096-token test.
The table uses a fresh process for the 16,384-token scenario.
All four requests, including the warmup, report zero cached prompt tokens.

## Q8_0

We imported both [Q8_0 shards](../../gb10/README.md#q8_0) with the same Ollama binary and launch settings.
Each slot count had a separate process. The 16,384-token scenario started in another fresh process.
All 60 requests reported zero cached tokens and returned 128 tokens.

Ollama reported 42 of 42 layers on the GPU and read the 20,752 MiB embedding tensor on demand.
The number of CPU mappings increased as the context buffers grew. The layer count alone cannot show where all the weights were stored.

| Streams | CUDA model buffer (MiB) | CPU mappings of 272 MiB each |
|---:|---:|---:|
| 1 | 29,077.97 | 21 |
| 4 | 26,354.90 | 30 |
| 8 | 22,549.97 | 45 |

The [Linux counters](q8/counters.csv) cover the server and its runner.
Each measured burst read between 31.6 and 476.8 MiB from storage.
The last column reports the total swap allocation in KiB at the end of each burst.
It does not measure swap traffic. The counters cannot distinguish embedding reads from other storage activity.

## Mixed NVFP4 GGUF

Ollama imported the [same file](../../../../harness/extended/rtx5090/nvfp4/README.md) as the other GGUF runs.
The runner reported 41 of 41 layers on the GPU and a CUDA model buffer of 20,829.69 MiB.
It read the 10,986 MiB embedding table on demand.
The [storage counters](nv/counters.csv) show reads during every measured burst.
The 16,384-token single-stream process and the four-stream process also had swap allocations.
The time to first token was higher with four streams than with eight in these separate processes.
The measurements cannot isolate the effect of concurrency from memory and storage conditions.

The [contention log](nv/contention.jsonl) covers two launcher invocations.
After the one-stream 512 and 4,096 tests finished, the launcher waited for 85 GiB of free host memory between servers.
The host had 24 GiB. We stopped the idle launcher (exit 143), set that threshold to 17 GiB and resumed with the three remaining processes.
The second invocation exited successfully. Neither monitor saw a competing GPU client.
No measured request crossed the restart. All 60 requests, including warmups, reported zero cached tokens and returned 128 tokens.
