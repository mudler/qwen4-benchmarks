# GB10 run settings

The test uses one NVIDIA GB10 with 128 GB of shared memory. The engines run in sequence.
Each slot count gets a fresh server. Each server runs one warmup burst and three measured bursts per prompt length.
These repetitions share a process and use different passages. The exercise measures serving speed, without model load time.

## Files and builds

| Artifact | Revision | SHA-256 |
|---|---|---|
| APEX I-Balanced v2 | [Qwen4-35B-A3B-APEX-GGUF](https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF), 38,006,269,984 bytes | `09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0` |
| llama-server | [llama.cpp e571a692](https://github.com/ggml-org/llama.cpp/commit/e571a692a21a9588bbd591c1f730f77cb2d8e963) | `099a48f1bf24044a65112fd470e0b8962dc37e0d16370ed684b82c20e9afd75c` |
| LocalAI | [f68b93e7](https://github.com/mudler/LocalAI/commit/f68b93e738562f4f1066dde478330786b71ad1fb) | `9cf77283a9cfa00a61232c5cd521a1e21ee26eec8884d44c35462103801eff75` |
| LocalAI backend | Same llama.cpp revision with 44 patches | `72a1cbd88b6b2f16e9986c4cefa948e08a025d7c2e06c82e4b87497a1e7691a9` |

Both llama.cpp builds target CUDA 13.0 and architecture 121a.
The launch settings request a unified pool of 32,768 tokens, a batch and microbatch of 2,048, and no drafting.
The stock log confirms slot counts and unified KV. It omits the effective microbatch size at the default verbosity.
Check the [replay instructions](../../../harness/extended/README.md) for request settings and counts.

Stock runs first, followed by LocalAI. Both report one, four, and eight slots with unified KV.
Stock requests flash attention explicitly. LocalAI selects it automatically.
LocalAI logs confirm a batch of 2,048 and prompt caching disabled.
The LocalAI API returns zero usage counters in this build. The client checks input counts against backend logs and retokenizes the output.

## Output checks

For APEX I-Balanced v2, LocalAI and stock llama.cpp return 128 tokens per measured stream.
The client hashes the concatenated UTF-8 response text. The hashes agree on all nine single-stream prompts.
They agree on zero of 12 responses with four streams and three of 24 responses with eight streams.
The throughput comparison holds the amount of work fixed. It cannot establish output equivalence.

## Ollama

[Ollama 0.40.21](https://github.com/ollama/ollama/releases/tag/v0.40.21) uses the same APEX I-Balanced v2 GGUF.
The Linux ARM64 binary has SHA-256 `2d40f7c94b5c2ece516323d281e1e33374017306260a3610b9a735a927a8376a`.
The engine logs confirm 32,768 tokens per slot, separate KV caches, batches and microbatches of 2,048, and 42 of 42 layers on the GPU.
We used raw generation, FP16 KV and flash attention.

After the 4,096-token tests, Ollama reused 2,048 tokens in each 16,384-token request.
The [excluded records](ollama/invalidated.jsonl) show those cache hits.

Two streams had 128 pieces and an engine count of 128, but retokenizing the complete response gave 127 tokens.
At 4,096 tokens, repetition two, two adjacent line breaks merged into a single token.
At four streams, repetition three, request index two, the tokenizer combined `[` and `from`.
Both requests stopped at the length limit. The 4,096-token response also repeated a short numeric pattern in a filename. The summary omits rates for that scenario.

## Strata

The [native model package](../../../harness/extended/native/README.md) contains the Balanced pack and a separate PLE table in Q8_0.
These results use different weights and a token ID interface.
Strata 0.1.77 for Linux ARM64 uses the default FP16 KV cache, a 32,768-token context and no drafting.
The SHA-256 of `strata-q4-lite` is `1fda839f585030ef830d86724f16b7345aeb55144396feb1db9f827205be18f0`.
The engine reported 10,240 experts on the GPU and none in host memory.

The [replay client](../../../harness/extended/README.md) sends an eight-token health check before each burst.
The client excludes these checks from the measurements.
It hashes the decoded output with special tokens retained and records the engine's generation count.

The GB10 client wrote Strata events to network storage.
To check the effect on timing, compare `tpot_ms × 127` with `server_decode_ms` in the [request rows](strata/requests.jsonl).
For the 45 measured requests, these intervals differ by less than 0.7 ms.
