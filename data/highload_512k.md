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
| LocalAI, DFlash2 | pending | pending | pending | pending | pending | pending |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 1800 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 15223 | 4111 | 25482 | 104066 | no data | no data |
| LocalAI, MTP | n/s | n/s | 8821 | n/s | failed | failed |
| LocalAI, DFlash2 | pending | pending | pending | pending | pending | pending |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 130 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 227 | 155 | 1393 | 3614 | no data | no data |
| LocalAI, MTP | n/s | n/s | 26 | n/s | failed | failed |
| LocalAI, DFlash2 | pending | pending | pending | pending | pending | pending |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 3 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 136 | 32 | 556 | 2350 | no data | no data |
| LocalAI, MTP | n/s | n/s | 5 | n/s | failed | failed |
| LocalAI, DFlash2 | pending | pending | pending | pending | pending | pending |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

![requests finished under heavy load](charts/capacity-512k.svg)

*How to read this: Each group of bars is one heavy-load test and each colour one engine. A full bar means every request finished. The engines do unequal work here, so this is a count of finished requests, not a speed comparison.*

#### Bursts on a busy server (half the slots already decoding)

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 16/16 | 32/32‡ | 64/64‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | pending | pending | pending | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, median (TTFT p50, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 7813 | 28927‡ | 75395‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | pending | pending | pending | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 29203 | 72199‡ | 151138‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | pending | pending | pending | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 347 | 889‡ | 2245‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | pending | pending | pending | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 238 | 466‡ | 1240‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | pending | pending | pending | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

`failed` and `n/s` entries are cells that did not start or are not supported in that run; the reasons are at the end of this report. Gaps in a cell with unequal work are not comparable between engines.

