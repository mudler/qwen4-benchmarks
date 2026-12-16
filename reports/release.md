# LocalAI v5.2.0 and master on Qwen4

We compared LocalAI v5.2.0 ([238b1cbd](https://github.com/mudler/LocalAI/commit/238b1cbdb5d3c60cb33e62f3afef347c520a6921), llama.cpp [a4e5552d](https://github.com/ggml-org/llama.cpp/commit/a4e5552dbbb8128d5a3335b7dafba40a45a24eac)) with master ([16714e5e](https://github.com/mudler/LocalAI/commit/16714e5e468e4a9b4dcd6c42c61d0067e1afc57b), llama.cpp [467be7e2](https://github.com/ggml-org/llama.cpp/commit/467be7e230bcba3ba9464fd6b3e594b3c6ed1beb)). Each side ran its own API frontend and matching backend. Both used the same weight files, prompts and [model settings](../harness/release/qwen4.yaml). Defaults such as speculative decoding and memory placement can change between versions.

Each cell reads **release → master**. Changes compare medians of the same matched warm bursts. Higher token rates are better. Lower times to first text are better. At one stream the overall rate includes the time to read the prompt. With multiple streams it counts all output tokens over the wall time of the burst.

## GB10

Measured on 2026-12-15. Both backends initialized multi-token prediction automatically. The configured draft limit was six tokens. In APEX runs with 4 and 8 streams, the release logged a pause in drafting. Master logged adaptive drafting at full concurrency.

| Weights | Streams | Input tokens each | Warm bursts each | Overall tokens/s | Decode tokens/s per stream | First text in ms |
| --- | ---: | ---: | ---: | --- | --- | --- |
| APEX I-Balanced | 1 | 512 | 6 | 66.38 → 70.84 (+6.7%) | 81.73 → 88.36 (+8.1%) | 391.39 → 369.39 (-5.6%) |
| APEX I-Balanced | 1 | 4,096 | 6 | 36.49 → 36.55 (+0.2%) | 84.83 → 78.93 (-7.0%) | 2,009.14 → 1,885.60 (-6.1%) |
| APEX I-Balanced | 1 | 16,384 | 6 | 12.73 → 14.23 (+11.8%) | 65.92 → 79.72 (+20.9%) | 8,159.70 → 7,442.18 (-8.8%) |
| APEX I-Balanced | 4 | 512 | 6 | 103.36 → 122.90 (+18.9%) | 33.96 → 42.40 (+24.9%) | 1,198.38 → 1,152.80 (-3.8%) |
| APEX I-Balanced | 8 | 512 | 6 | 129.26 → 147.63 (+14.2%) | 23.45 → 30.36 (+29.5%) | 2,488.31 → 2,375.00 (-4.6%) |

| Weights | Streams | Input tokens each | Prefill tokens/s | Initial first text in ms | Matching warm responses |
| --- | ---: | ---: | --- | --- | ---: |
| APEX I-Balanced | 1 | 512 | 1,490.68 → 1,536.14 (+3.0%) | 32,550.16 → 38,716.32 (+18.9%) | 0/6 |
| APEX I-Balanced | 1 | 4,096 | 2,128.00 → 2,266.33 (+6.5%) | — | 0/6 |
| APEX I-Balanced | 1 | 16,384 | 2,059.29 → 2,264.57 (+10.0%) | — | 0/6 |
| APEX I-Balanced | 4 | 512 | 487.21 → 515.49 (+5.8%) | 38,771.02 → 40,023.54 (+3.2%) | 3/24 |
| APEX I-Balanced | 8 | 512 | 246.96 → 260.33 (+5.4%) | 40,826.27 → 41,027.76 (+0.5%) | 4/48 |

## RTX 5090

Measured on 2026-12-16. Both backends initialized multi-token prediction automatically. The configured draft limit was six tokens. In APEX runs with 4 and 8 streams, the release logged a pause in drafting. Master logged adaptive drafting at full concurrency. In at least one fresh 16,384-token launch, master selected plain decoding and later resumed drafting.

| Weights | Streams | Input tokens each | Warm bursts each | Overall tokens/s | Decode tokens/s per stream | First text in ms |
| --- | ---: | ---: | ---: | --- | --- | --- |
| APEX I-Balanced | 1 | 512 | 6 | 118.67 → 101.07 (-14.8%) | 184.43 → 225.68 (+22.4%) | 510.48 → 709.74 (+39.0%) |
| APEX I-Balanced | 1 | 4,096 | 6 | 26.56 → 25.40 (-4.3%) | 183.62 → 180.64 (-1.6%) | 4,244.11 → 4,360.57 (+2.7%) |
| APEX I-Balanced | 1 | 16,384 | 6 | 24.87 → 12.17 (-51.1%) | 195.02 → 193.49 (-0.8%) | 5,408.62 → 9,818.57 (+81.5%) |
| APEX I-Balanced | 4 | 512 | 6 | 218.84 → 260.12 (+18.9%) | 92.51 → 102.14 (+10.4%) | 976.57 → 729.65 (-25.3%) |
| APEX I-Balanced | 8 | 512 | 6 | 326.66 → 291.42 (-10.8%) | 61.37 → 60.93 (-0.7%) | 1,273.43 → 1,284.99 (+0.9%) |

| Weights | Streams | Input tokens each | Prefill tokens/s | Initial first text in ms | Matching warm responses |
| --- | ---: | ---: | --- | --- | ---: |
| APEX I-Balanced | 1 | 512 | 1,232.61 → 749.00 (-39.2%) | 24,627.69 → 27,039.68 (+9.8%) | 0/6 |
| APEX I-Balanced | 1 | 4,096 | 976.92 → 949.53 (-2.8%) | — | 0/6 |
| APEX I-Balanced | 1 | 16,384 | 3,952.51 → 1,696.82 (-57.1%) | — | 0/6 |
| APEX I-Balanced | 4 | 512 | 585.97 → 975.87 (+66.5%) | 22,738.57 → 20,480.53 (-9.9%) | 3/24 |
| APEX I-Balanced | 8 | 512 | 489.05 → 486.47 (-0.5%) | 26,490.71 → 25,314.45 (-4.4%) | 5/48 |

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
| GB10 | 16,384 (2,048 cached) | 14,336 | 6 | 2,053.27 → 2,263.58 (+10.2%) | 7,058.95 → 6,393.83 (-9.4%) |
| Thor | 16,384 (2,048 cached) | 14,336 | 6 | 1,091.55 → 1,346.04 (+23.3%) | 13,210.64 → 10,717.53 (-18.9%) |

On GB10, warm text matched between the two prompt sequences 0/6 on release and 2/6 on master.

On Thor, warm text matched between the two prompt sequences 2/6 on release and 1/6 on master.

## Reading the comparison

A full row has two independent launch pairs with the order reversed and three warm bursts per launch. Three bursts indicate a single matched pair. A dash means no estimate. The initial 512-token burst includes model loading after API readiness. It excludes process startup and can benefit from the file cache. Only the 512-token rows report initial latency. The first burst at each other length is a warmup.

Each stream requested 128 tokens. We verified input and output lengths using backend counters. Matching responses count identical streamed text for the same input index and repetition. Slot scheduling and model defaults can change text even at temperature zero. This check does not score answer quality.

The collector flagged 0 launch and prompt combinations. Among valid records, 61 warm bursts showed server disk reads and 4 launch and prompt combinations showed sampled server swap. These measurements stay in the comparison. The sample is small, so a change of a few percent can reflect run variation.

[Model revisions and summary](../data/release/summary.json) · [Measurements](../data/release/measurements.json) · [Method and replay](../harness/release/README.md)
