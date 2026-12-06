# Ollama on Spark: admission, completion and stalls

The workload runner exited **0** after 18 replays. That means it collected the traces, not that every cell qualified: all 390 requests received HTTP 200 and began streaming, but only 340 reached the output cap. Another 17 returned a clean early stop; 33 returned partial text followed by `prediction aborted, token repeat limit reached`. No request was retried.

| Workload | Offered | At cap | Early stop | Partial | TTFT p50 / p95 (s) | TPOT p50 / p95 (ms) | Text gaps >400 ms | Longest gap (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 64 arrivals, 8 slots | 192 | 190 | 2 | 0 | 32.51 / 135.03 | 40.8 / 43.2 | 6 | 0.75 |
| Mixed: chats | 24 | 8 | 0 | 16 | 1.01 / 11.43 | 97.6 / 174.4 | 390 | 8.35 |
| Mixed: document | 3 | 3 | 0 | 0 | 14.89 / 33.45 | 42.5 / 44.4 | 0 | 0.14 |
| Chats only | 24 | 9 | 0 | 15 | 1.03 / 6.50 | 41.4 / 70.8 | 1 | 5.74 |
| 4K fit, P1 | 3 | 3 | 0 | 0 | 2.44 / 2.46 | 17.8 / 17.9 | 0 | 0.04 |
| 4K fit, P16 | 48 | 40 | 7 | 1 | 19.37 / 43.99 | 148.2 / 237.8 | 564 | 4.95 |
| 4K fit, P32 | 96 | 87 | 8 | 1 | 34.41 / 61.89 | 244.5 / 350.4 | 2,546 | 4.27 |

![Requests reaching their cap](../charts/ollama-workloads-at-cap.svg)
![P95 time to first text](../charts/ollama-workloads-ttft.svg)

**Actual work.** Three fresh-daemon repetitions per cell, one excluded warmup each. Ollama v0.40.21 used the verified Qwen4 APEX GGUF (`2442fe554c3f0a09dcdb39c84f1d8013623206ed5cd9c617480706be59650792`), raw streaming generate, seed 1, temperature 0, drafting off. Requests were checked against the canonical short, mixed or fit prompts. The chats-only replay used exactly the mixed trace’s eight chat rows and release times, without the document. The loaded Qwen tokenizer counted each request, and the runner’s new-prompt counts matched the trace multiset in every repetition: short 128→128, chat 64→256, document 32,768→32, fit 4,096→256 (input→output cap). All 357 complete responses confirmed their input count and zero reused input tokens. Partial streams lack terminal counts: chunk counts are not token counts, and TPOT is not imputed. Backend tasks are not individually ID-correlated to simultaneous HTTP requests.

**Slots and overlap.** Logs verified fixed, non-unified KV and 42/42 layers offloaded. At 131,072 tokens per slot the short burst reached 8 active backend tasks out of 8 slots; mixed reached 9/16, chats-only 8/16. All eight chat tasks were active when the runner began the document in all three mixed reps. Only **1, 8, 8** chat streams respectively had already emitted first text and had more text to come when the client sent the document at t=3 s. Active tasks and observable decoding are different measures. Mixed drain times were 45.87, 26.34 and 26.11 s; short-burst drains were 146.48, 49.23 and 49.61 s. The repeat-limit failures occurred with and without the document. The document coincided with many more long text gaps, not proof it caused every chat failure.

**Qualification.** TTFT is send to first nonempty text (partials included); TPOT is first-to-last nonempty text divided by terminal output tokens minus one (completed requests only). Percentiles pool individual requests across three reps, nearest rank. Gaps are client text-delivery gaps. These are service outcomes, not equal-work engine throughput rankings. Only short-burst rep 0 had a fully capped burst with no runner truncation flag; the other two each stopped one request early. The fit controls used 4,352 tokens **per slot**, not 131,072, and reached 1/1, 16/16 and 32/32 active tasks. The runner marked releases `truncated=1` at the fit boundary (3, 40 and 87 flags across reps respectively), even where the full input and requested output count were recorded. Do not treat fit as clean evidence of untruncated speed.

**No recovery result.** The legacy 100,000-token shared-pool pressure/overload and 16,384-token shared-pool recovery cells were not run. Fixed slot partitions are not equivalent to a shared pool with paged admission/preemption. No post-drain probe was sent. The warmups, successful drains and controller exit do not establish recovery or request resumption.

[Per-request work, latency and stalls](../data/ollama-workloads-requests.csv) · [Per-rep capacity, overlap and qualification](../data/ollama-workloads-cells.csv). Blank token or TPOT values mean unavailable. Job `aa3be5b6-d769-43a1-ae04-9ffa440dbf2f`, run `ollama-workloads.CmbFfU`: job exit `0 complete`, controller exit 0, and the post-run queue showed the next job running.
