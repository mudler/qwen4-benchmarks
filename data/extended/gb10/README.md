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
The primary table uses a fresh process for 16,384 tokens. The warmup and three measured requests reported zero cache hits.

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

## Q8_0

The [unsloth Q8_0 revision](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/Q8_0)
contains two GGUF shards. Keep both in the same directory.
They total 59,993,231,392 bytes. Check both SHA-256 digests before loading the model.

| Shard | Bytes | SHA-256 |
|---|---:|---|
| Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf | 38,232,743,776 | `6c05843b3969dfe5cddd363859390cbd3c945442feee71928c03a15ac539ba04` |
| Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf | 21,760,487,616 | `537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e` |

For llama.cpp and LocalAI, point the model setting to the first shard.
For Ollama, import both files in one model with this Modelfile.

```text
FROM ./Qwen4-35B-A3B-Q8_0-*.gguf
PARAMETER num_ctx 32768
PARAMETER num_batch 2048
PARAMETER temperature 0
PARAMETER seed 1
```

LocalAI ran first for Q8_0. Its memory fit logs report 41 GPU layers, zero expert layers on the CPU and no expert streaming.
For both APEX and Q8_0, the LocalAI backend timing logs confirm 128 generated tokens for all 60 requests per model, including the warmups.
Each slot count had a separate process with a shared KV pool of 32,768 tokens.

For Q8_0, the SHA-256 digests of the LocalAI and stock llama.cpp responses match on all nine measured single-stream requests.
One of 12 outputs matches at four streams and four of 24 match at eight streams.
The concurrent measurements compare request rates for the same prompts and output lengths. The generated text differs.

The first Q8_0 Ollama process stopped at the job time limit during the 4,096-token case.
The [six completed requests](q8/ollama/interrupted.jsonl) remain available for diagnosis.
The report uses a new process that completed both the 512-token and 4,096-token series with one stream.
We restarted Ollama separately for the 16,384-token case and for each concurrent series.
All 60 primary requests reported zero cache hits and 128 generated tokens.
The engine logs confirm 42 of 42 layers on the GPU, a batch and microbatch of 2,048 and a separate 32,768-token cache per slot.

## Mixed NVFP4 GGUF

The [WhiskyAKM model](../../../harness/extended/rtx5090/nvfp4/README.md) contains 33,913,089,888 bytes.
Its SHA-256 is `d909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50`.
Use the same settings as for APEX and point each server at this GGUF.

Stock llama.cpp ran first. Both servers confirmed one, four and eight slots with unified KV.
LocalAI reported 41 GPU layers and zero expert layers on the CPU for every slot count.
The backend logs confirmed the full prompt counts and 128 generated tokens for all 60 requests, including warmups.
The output hashes matched on all nine single-stream prompts, zero of 12 prompts at four streams and two of 24 at eight.

Ollama offloaded 41 of 41 layers. Its model buffers used 20,829.69 MiB on CUDA and 10,986.57 MiB on the CPU.
All four processes confirmed flash attention, a batch and microbatch of 2,048 and separate 32,768-token KV caches.
The 16,384-token case used a fresh process. All 60 requests reported zero cache hits and 128 generated tokens.
