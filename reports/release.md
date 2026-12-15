# LocalAI v5.2.0 and master on Qwen4

We compared LocalAI v5.2.0 ([238b1cbd](https://github.com/mudler/LocalAI/commit/238b1cbdb5d3c60cb33e62f3afef347c520a6921), llama.cpp [a4e5552d](https://github.com/ggml-org/llama.cpp/commit/a4e5552dbbb8128d5a3335b7dafba40a45a24eac)) with master ([16714e5e](https://github.com/mudler/LocalAI/commit/16714e5e468e4a9b4dcd6c42c61d0067e1afc57b), llama.cpp [467be7e2](https://github.com/ggml-org/llama.cpp/commit/467be7e230bcba3ba9464fd6b3e594b3c6ed1beb)). Each side ran its own API frontend and matching backend. Both used the same weight files, prompts and [model settings](../harness/release/qwen4.yaml). Defaults such as speculative decoding and memory placement can change between versions.

Each cell reads **release → master**. Changes compare medians of the same matched warm bursts. Higher token rates are better. Lower times to first text are better. At one stream the overall rate includes the time to read the prompt. With multiple streams it counts all output tokens over the wall time of the burst.

## Thor

Measured on 2026-12-15. Both backends initialized multi-token prediction automatically. The configured draft limit was six tokens. In APEX runs with 4 and 8 streams, the release logged a pause in drafting. Master logged adaptive drafting at full concurrency. In at least one fresh 16,384-token launch, master selected plain decoding and later resumed drafting.

| Weights | Streams | Input tokens each | Warm bursts each | Overall tokens/s | Decode tokens/s per stream | First text in ms |
| --- | ---: | ---: | ---: | --- | --- | --- |
| APEX I-Balanced | 1 | 512 | 6 | 47.12 → 56.57 (+20.0%) | 60.32 → 74.46 (+23.4%) | 610.30 → 557.74 (-8.6%) |
| APEX I-Balanced | 1 | 4,096 | 6 | 23.01 → 26.01 (+13.0%) | 64.70 → 67.31 (+4.0%) | 3,602.53 → 3,035.89 (-15.7%) |
| APEX I-Balanced | 1 | 16,384 | 6 | 7.40 → 8.75 (+18.2%) | 55.85 → 52.50 (-6.0%) | 15,014.86 → 12,205.98 (-18.7%) |
| APEX I-Balanced | 4 | 512 | 6 | 77.36 → 103.00 (+33.1%) | 26.54 → 39.54 (+49.0%) | 1,845.40 → 1,572.89 (-14.8%) |
| APEX I-Balanced | 8 | 512 | 6 | 92.29 → 106.41 (+15.3%) | 17.64 → 21.97 (+24.5%) | 3,883.55 → 3,355.86 (-13.6%) |

| Weights | Streams | Input tokens each | Prefill tokens/s | Initial first text in ms | Matching warm responses |
| --- | ---: | ---: | --- | --- | ---: |
| APEX I-Balanced | 1 | 512 | 872.87 → 955.14 (+9.4%) | 22,503.90 → 26,145.01 (+16.2%) | 2/6 |
| APEX I-Balanced | 1 | 4,096 | 1,151.57 → 1,370.61 (+19.0%) | — | 0/6 |
| APEX I-Balanced | 1 | 16,384 | 1,099.42 → 1,354.67 (+23.2%) | — | 0/6 |
| APEX I-Balanced | 4 | 512 | 290.18 → 343.25 (+18.3%) | 26,498.32 → 26,941.88 (+1.7%) | 2/24 |
| APEX I-Balanced | 8 | 512 | 138.96 → 164.16 (+18.1%) | 29,148.07 → 28,914.19 (-0.8%) | 5/48 |

## Separate check after 4,096-token requests

In the original sequence, the 16,384-token prompts shared a long prefix with the preceding 4,096-token set. Both backends restored a 2,048-token checkpoint despite the request to disable prompt caching. The rates below count the 14,336 newly evaluated tokens. A separate test uses fresh processes to measure full prompts.

| Device | Input tokens | Newly evaluated | Warm bursts each | Prefill tokens/s | First text in ms |
| --- | ---: | ---: | ---: | --- | --- |
| Thor | 16,384 (2,048 cached) | 14,336 | 6 | 1,091.55 → 1,346.04 (+23.3%) | 13,210.64 → 10,717.53 (-18.9%) |

On Thor, warm text matched between the two prompt sequences 2/6 on release and 1/6 on master.

## Reading the comparison

A full row has two independent launch pairs with the order reversed and three warm bursts per launch. Three bursts indicate a single matched pair. A dash means no estimate. The initial 512-token burst includes model loading after API readiness. It excludes process startup and can benefit from the file cache. Only the 512-token rows report initial latency. The first burst at each other length is a warmup.

Each stream requested 128 tokens. We verified input and output lengths using backend counters. Matching responses count identical streamed text for the same input index and repetition. Slot scheduling and model defaults can change text even at temperature zero. This check does not score answer quality.

All launches passed the process and length checks. During warm bursts the monitor recorded no server disk reads. It detected no server swap. The sample is small, so a change of a few percent can reflect run variation.

[Model revisions and summary](../data/release/summary.json) · [Measurements](../data/release/measurements.json) · [Method and replay](../harness/release/README.md)
