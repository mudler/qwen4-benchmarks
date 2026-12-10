### High load and paged serving

These cells push the server past comfortable load: bursts on a server that is already decoding (`busy-*`), a pool smaller than the offered work (`4k-pressure`, `overload`, `recovery`), and long and short traffic mixed (`mixed-*`, `osteady*`). Differences between engines are expected here, not in the short cells. In this phase each cell ran once (n=1). Counts are shown as completed requests over offered requests. Only LocalAI with paging on ran in this phase: the LocalAI paging-off arm was not run, so there is no paging on/off comparison yet.

#### Capacity-only cells (counts and latency only, no tok/s)

The engines do unequal work here, so no speed is given. TTFT p99 and the number of gaps over 200 ms and 400 ms between streamed chunks are client-side values over the requests that completed.

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 32/32 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 9/9 | 9/9 | 32/32 | 64/64 | 0/32 | 0/16 |
| LocalAI, MTP | n/s | n/s | 32/32 | n/s | failed | failed |
| LocalAI, DFlash2 | 9/9 | 9/9 | 32/32 | 64/64 | 16/32‡ | 16/16 |
| Ollama, MTP | n/s | n/s | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 1718 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 15262 | 4161 | 25629 | 104358 | no data | no data |
| LocalAI, MTP | n/s | n/s | 9185 | n/s | failed | failed |
| LocalAI, DFlash2 | 810 | 5370 | 3498 | 28811 | 438188‡ | 824800 |
| Ollama, MTP | n/s | n/s | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 116 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 232 | 73 | 1522 | 3951 | no data | no data |
| LocalAI, MTP | n/s | n/s | 24 | n/s | failed | failed |
| LocalAI, DFlash2 | 8 | 0 | 322 | 724 | 6142‡ | 2532 |
| Ollama, MTP | n/s | n/s | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 7 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 136 | 32 | 877 | 2078 | no data | no data |
| LocalAI, MTP | n/s | n/s | 5 | n/s | failed | failed |
| LocalAI, DFlash2 | 8 | 0 | 94 | 76 | 3155‡ | 2438 |
| Ollama, MTP | n/s | n/s | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

![requests finished under heavy load](charts/capacity-256k.svg)

*How to read this: Each group of bars is one heavy-load test and each colour one engine. A full bar means every request finished. The engines do unequal work here, so this is a count of finished requests, not a speed comparison.*

#### Bursts on a busy server (half the slots already decoding)

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 16/16‡ | 32/32‡ | 64/64‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 16/16‡ | 32/32 | 64/64‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, median (TTFT p50, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 6443‡ | 28595‡ | 74476‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 5306‡ | 15335 | 37766‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 25166‡ | 76174‡ | 155094‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 10833‡ | 31409 | 76673‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 338‡ | 1042‡ | 2256‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 12‡ | 47 | 144‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 202‡ | 598‡ | 1018‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 1‡ | 28 | 49‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

`failed` and `n/s` entries are cells that did not start or are not supported in that run; the reasons are at the end of this report. Gaps in a cell with unequal work are not comparable between engines.

