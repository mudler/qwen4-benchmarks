# RTX 5090 Ollama measurements

[Ollama 0.40.21](https://github.com/ollama/ollama/releases/tag/v0.40.21) uses the [same APEX I-Balanced v2 weights as GB10](../../gb10/README.md).
The Linux AMD64 binary has SHA-256 `0b879e7ffffde8e814fd588c0699a3f0eca4bbc5d7dc86f8c80026c70e79997f`.

The launch requests flash attention, FP16 KV and one, four or eight streams.
The server logs show 32,768 context tokens per stream, separate KV caches and a batch and microbatch size of 2,048.
The runner offloads all 42 layers. It reads the 10,986 MiB per-layer embedding tensor on demand.
GPU memory samples peaked at 26,347 MiB for one stream, 29,035 MiB for four and 31,407 MiB for eight.
The test did not measure disk reads for this runner. Lazy reads can include storage access.

The [excluded records](invalidated.jsonl) cover the initial 16,384-token requests.
Each reused 2,048 prompt tokens after the 4,096-token test.
The table uses a fresh process for the 16,384-token scenario.
All four requests, including the warmup, report zero cached prompt tokens.
