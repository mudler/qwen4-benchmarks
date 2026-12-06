# DGX Spark benchmark gallery

Start with the two matched-context charts: one shows how much output a burst delivered; the other shows how long an HTTP user waited for the first text. **P is the number of simultaneous requests.** A 131,072-token sequence limit describes capacity, not prompt length: each fresh short request evaluated 128 input tokens and generated 128 output tokens. Rates are medians, not peaks. See the [test method](method.md) for the replay and timing rules.

## Fresh short requests: matched sequence limit

### Throughput across HTTP and native protocols

![Aggregate output tokens per wall second for three HTTP servers and the native Strata engine](../charts/scaling-matched.svg)

LocalAI and stock llama.cpp share their context pools; Ollama reserves the limit for each slot. Strata uses different model files and emits native token IDs. The chart shows completed bursts, not a same-interface speed ranking. Ollama and Strata P32 were not launched after memory preflight; neither missing point is zero. [HTTP medians](../data/scaling-medians.csv) · [Native bursts](../data/strata.csv) · [Scaling report](scaling.md)

### HTTP only: time to first text

![Median milliseconds to first nonempty HTTP text versus concurrency at a 131,072-token sequence limit](../charts/ttft-matched-http.svg)

Lower is better. At P16, stock returned first text in 1.38 s, Ollama in 1.54 s and LocalAI in 1.55 s. Each point is the median of three within-burst request medians, from client start to first nonempty text. The timer includes waiting and prefill; it is not kernel time. Strata’s first native token ID is a different endpoint and is excluded. [Exact medians](../data/scaling-medians.csv) · [Individual bursts](../data/scaling-bursts.csv)

## HTTP: equal total context

![Wall throughput for Ollama and LocalAI with a fixed total token budget](../charts/scaling-equal-total.svg)

Here 131,072 tokens is the **whole server budget**. At P32, Ollama’s fixed slots hold 4,096 tokens each; LocalAI shares its pool. Both complete this burst. The LocalAI points are the same measurements as in the matched-limit view, not another replication. [Data](../data/scaling-medians.csv) · [Capacity explanation](scaling.md)

## HTTP: fresh prompts, drafting off versus on

![HTTP TTFT (ms) by active streams, draft-off versus native MTP](../charts/drafting-fresh-ttft.svg)

![Per-user decode (tokens/s) by active streams, draft-off versus native MTP](../charts/drafting-fresh-decode.svg)

![Aggregate wall (tokens/s) by active streams, draft-off versus native MTP](../charts/drafting-fresh-wall.svg)

Only three-pair medians are shown. LocalAI at 32 has two valid pairs; see the [fresh drafting results and exclusions](results.md).

## HTTP: earlier repeated-prompt drafting off versus on

![Per-user decode rate with one active stream and eight configured slots](../charts/drafting-solo.svg)

With seven slots idle, multi-token prediction (MTP) increased per-user decode rate on both servers. This measures the interval after first text, not the initial wait. [Data](../data/drafting.csv) · [Drafting report](drafting.md)

![Percent change in aggregate throughput when all slots are occupied](../charts/drafting-wall.svg)

With every slot busy, neither server gained wall throughput from enabling MTP. Stock continued proposing draft tokens; LocalAI paused drafting. Each percentage compares a server with its own draft-off run. [Data](../data/drafting.csv)

## HTTP: queues, documents and ongoing chats

![Time to drain a burst of 64 simultaneous requests through eight slots](../charts/workloads-overload.svg)

Both servers completed all requests. Drain time ends at the **last** terminal response; it is not a measurement of any one request’s queue time. [Data](../data/workloads-overload.csv) · [Workload report](workloads.md)

![First-text latency by document length on a warm single-slot server](../charts/workloads-long.svg)

One previously unseen document entered a warm server. The y-axis measures seconds until the client saw text, not backend prompt tokens per second. [Data](../data/workloads-long.csv)

![Worst streaming pause across eight chats, with and without a long document](../charts/workloads-mixed.svg)

A 32,768-token document arrived while eight chats were streaming. Compare each server with its chats-only control: the gap is what an ongoing chat experienced, not how long the document took. [Data](../data/workloads-mixed.csv)

![Worst chat gap under adaptive and disabled LocalAI prefill budgets](../charts/workloads-budget-gap.svg)

Changing only LocalAI’s prefill budget reduced the longest chat pause from 1,000 ms with the budget off to 225 ms with it adaptive. Paging stayed on. [Paired-run data](../data/workloads-budget.csv)

![Document time to first text under the same two LocalAI prefill budgets](../charts/workloads-budget-ttft.svg)

The other side of that trade: the adaptive budget added 8.59 s before the document returned its first text. These are the same paired runs as the chat-gap chart. [Paired-run data](../data/workloads-budget.csv)

## Native token-ID protocol: fresh single-stream drafting

![Strata time to first native token ID with MTP off and on](../charts/strata-mtp-ttft.svg)

First-ID latency was 121.9 ms off and 121.2 ms on, even though wall throughput rose. This is native request start to first output ID, not HTTP first text. Concurrent MTP was not measured. [Data](../data/strata-mtp.csv) · [Strata report](strata.md)

## Historical: repeated prompts, not fresh comparisons

### HTTP replay

![Historical repeated-prompt wall throughput of the three HTTP servers](../charts/scaling-historical.svg)

The same number of output tokens did not imply the same prefill work. For example, the P32 bursts evaluated 4,476 input tokens on LocalAI, 4,228 on Ollama and 12,288 on stock in total. [Burst counts](../data/scaling-bursts.csv) · [Medians](../data/scaling-medians.csv)

### Native replay

![Historical native Strata throughput at one to 32 streams](../charts/strata.svg)

Strata’s original replay used a 2,048-token context and repeated prompts with session reuse enabled. Its P32 result belongs here, not in the fresh 131,072-token comparison. [Data: repeated prompt set](../data/strata.csv)

### Cross-protocol overview

![Historical HTTP throughput alongside Strata’s native repeated-prompt replay](../charts/scaling-four-engines.svg)

This brings the preceding two historical views together; it is not a fourth HTTP server or another experiment. Model format, interface and context differ. [HTTP medians](../data/scaling-medians.csv) · [Native bursts](../data/strata.csv)

## Ollama: native drafting and time to first text

![Ollama HTTP time to first text with native MTP on and off at 131K context](../charts/ollama-mtp-ttft.svg)

Drafting delayed first text at all three measured loads. At four streams the median rose from 446 to 509 ms. Each request did equal token work, but none of the 39 paired outputs matched exactly. [Report](ollama.md) · [Data](../data/ollama-mtp.csv)

## Time per output token

![Time per output token across concurrent requests](../charts/tpot-scaling.svg)

![Time per output token with drafting off and on](../charts/tpot-paired-mtp.svg)

[Timing definition and coverage](tpot.md) · [Request-level CSV](../data/tpot-requests.csv) · [Summary](../data/tpot-summary.csv)

## Ollama under load: completion and tail latency

![Requests reaching their requested output length](../charts/ollama-workloads-at-cap.svg)

![Ollama p95 time to first text](../charts/ollama-workloads-ttft.svg)

[Workload report](ollama-workloads.md) · [Per-request data](../data/ollama-workloads-requests.csv). HTTP success alone does not establish a full completion.

## Strata: explicit-slot admission under load

![Strata requests completed and rejected](../charts/strata-workloads-status.svg)

Each 64-arrival trial completed eight requests and rejected 56 at occupied slots. This is native slot admission, not HTTP queueing. [Report](strata-workloads.md) · [Per-repetition data](../data/strata-workloads.csv)

## When requests exceed the KV pool

![Requests reaching their output cap under KV pressure](../charts/paged-capacity.svg)

[Capacity report](paged-capacity.md) · [Per-run counts](../data/paged-counts.csv) · [Scenario coverage](../data/paged-coverage.csv). Compare completions rather than throughput when engines return different output lengths.
