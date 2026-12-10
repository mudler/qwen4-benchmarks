### High load and paged serving

These cells push the server past comfortable load: bursts on a server that is already decoding (`busy-*`), a pool smaller than the offered work (`4k-pressure`, `overload`, `recovery`), and long and short traffic mixed (`mixed-*`, `osteady*`). Differences between engines are expected here, not in the short cells. In this phase each cell ran once (n=1). Counts are shown as completed requests over offered requests. Only LocalAI with paging on ran in this phase: the LocalAI paging-off arm was not run, so there is no paging on/off comparison yet.

#### Capacity-only cells (counts and latency only, no tok/s)

The engines do unequal work here, so no speed is given. TTFT p99 and the number of gaps over 200 ms and 400 ms between streamed chunks are client-side values over the requests that completed.

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | 4k-pressure-P32 | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | pending | - | - | - | - | - | - |
| stock llama.cpp, MTP | n/s | 9/9 | 9/9 | 32/32 | 64/64 | 0/32 | 0/16 |
| stock llama.cpp, DFlash2 | 0/32 | 9/9 | 9/9 | 32/32 | 64/64 | 0/32 | 0/16 |
| LocalAI, no drafting | pending | - | - | - | - | - | - |
| LocalAI, MTP | n/s | 9/9 | 9/9 | 32/32 | 64/64 | 32/32‡ | 16/16‡ |
| LocalAI, DFlash2 | 32/32‡ | 9/9‡ | 9/9 | 32/32 | 64/64 | 32/32‡ | 16/16 |
| Ollama, MTP | n/s | pending | pending | pending | pending | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | 4k-pressure-P32 | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | pending | - | - | - | - | - | - |
| stock llama.cpp, MTP | n/s | 15019 | 3602 | 629 | 19106 | no data | no data |
| stock llama.cpp, DFlash2 | no data | 15317 | 4143 | 2599 | 83508 | no data | no data |
| LocalAI, no drafting | pending | - | - | - | - | - | - |
| LocalAI, MTP | n/s | 834 | 5426 | 608 | 23480 | 505369‡ | 412083‡ |
| LocalAI, DFlash2 | 243105‡ | 920‡ | 5375 | 1015 | 17842 | 529109‡ | 398113 |
| Ollama, MTP | n/s | pending | pending | pending | pending | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | 4k-pressure-P32 | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | pending | - | - | - | - | - | - |
| stock llama.cpp, MTP | n/s | 136 | 41 | 119 | 1120 | no data | no data |
| stock llama.cpp, DFlash2 | no data | 236 | 141 | 1906 | 6338 | no data | no data |
| LocalAI, no drafting | pending | - | - | - | - | - | - |
| LocalAI, MTP | n/s | 8 | 8 | 31 | 518 | 3269‡ | 1048‡ |
| LocalAI, DFlash2 | 3290‡ | 8‡ | 0 | 176 | 1390 | 7378‡ | 1328 |
| Ollama, MTP | n/s | pending | pending | pending | pending | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | 4k-pressure-P32 | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | pending | - | - | - | - | - | - |
| stock llama.cpp, MTP | n/s | 128 | 32 | 3 | 221 | no data | no data |
| stock llama.cpp, DFlash2 | no data | 136 | 32 | 1019 | 4212 | no data | no data |
| LocalAI, no drafting | pending | - | - | - | - | - | - |
| LocalAI, MTP | n/s | 8 | 0 | 5 | 0 | 2389‡ | 1048‡ |
| LocalAI, DFlash2 | 2515‡ | 8‡ | 0 | 40 | 75 | 3283‡ | 1260 |
| Ollama, MTP | n/s | pending | pending | pending | pending | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s | n/s |

![requests finished under heavy load](charts/capacity-128k.svg)

*How to read this: Each group of bars is one heavy-load test and each colour one engine. A full bar means every request finished. The engines do unequal work here, so this is a count of finished requests, not a speed comparison.*

#### Bursts on a busy server (half the slots already decoding)

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | - | - | - | pending | pending | pending |
| stock llama.cpp, MTP | 16/16 | 32/32 | 64/64‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 16/16‡ | 32/32‡ | 64/64‡ | 32/32‡ | 64/64‡ | 128/128‡ |
| LocalAI, no drafting | - | - | - | pending | pending | pending |
| LocalAI, MTP | 16/16 | 32/32 | 64/64‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 16/16 | 32/32‡ | 64/64‡ | 32/32 | 64/64‡ | 128/128‡ |
| Ollama, MTP | pending | pending | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, median (TTFT p50, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | - | - | - | pending | pending | pending |
| stock llama.cpp, MTP | 4730 | 14825 | 38756‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 2157‡ | 3336‡ | 35827‡ | 9435‡ | 56893‡ | 175619‡ |
| LocalAI, no drafting | - | - | - | pending | pending | pending |
| LocalAI, MTP | 5282 | 14872 | 37198‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 1343 | 2099‡ | 20171‡ | 9316 | 25987‡ | 61562‡ |
| Ollama, MTP | pending | pending | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | - | - | - | pending | pending | pending |
| stock llama.cpp, MTP | 13326 | 35800 | 75137‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 2164‡ | 29196‡ | 107921‡ | 61402‡ | 159708‡ | 368620‡ |
| LocalAI, no drafting | - | - | - | pending | pending | pending |
| LocalAI, MTP | 10767 | 30585 | 73778‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 1651 | 17778‡ | 38375‡ | 19225 | 52994‡ | 124952‡ |
| Ollama, MTP | pending | pending | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | - | - | - | pending | pending | pending |
| stock llama.cpp, MTP | 123 | 346 | 815‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 1045‡ | 2213‡ | 4761‡ | 2514‡ | 4586‡ | 9413‡ |
| LocalAI, no drafting | - | - | - | pending | pending | pending |
| LocalAI, MTP | 11 | 25 | 60‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 17 | 68‡ | 130‡ | 45 | 103‡ | 216‡ |
| Ollama, MTP | pending | pending | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | - | - | - | pending | pending | pending |
| stock llama.cpp, MTP | 31 | 73 | 259‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 217‡ | 781‡ | 2697‡ | 1010‡ | 2574‡ | 6152‡ |
| LocalAI, no drafting | - | - | - | pending | pending | pending |
| LocalAI, MTP | 1 | 22 | 34‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 7 | 27‡ | 89‡ | 27 | 86‡ | 108‡ |
| Ollama, MTP | pending | pending | pending | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

`failed` and `n/s` entries are cells that did not start or are not supported in that run; the reasons are at the end of this report. Gaps in a cell with unequal work are not comparable between engines.

