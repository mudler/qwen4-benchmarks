# Chart gallery

Every chart in this repository, grouped by topic, each with a one-line description and links to its data and report. **P is the number of simultaneous requests.** A 131,072-token sequence limit describes capacity, not prompt length: each fresh short request evaluated 128 input tokens and generated 128 output tokens. Rates are medians of three warm bursts, not peaks. See the [test method](method.md) for the replay and timing rules.

## Throughput and latency

| Chart | What it shows | Data · Report |
|---|---|---|
| ![Aggregate output tokens per wall second for three HTTP servers and the native Strata engine](../charts/scaling-matched.svg) scaling-matched | Aggregate output tok/s at a matched 131,072-token per-request limit, P1–P32, across all four engines. | [scaling-medians.csv](../data/scaling-medians.csv) · [scaling report](scaling.md) |
| ![Median milliseconds to first nonempty HTTP text versus concurrency at a 131,072-token sequence limit](../charts/ttft-matched-http.svg) ttft-matched-http | Median time to first nonempty HTTP text versus concurrency; the timer includes waiting and prefill. | [scaling-medians.csv](../data/scaling-medians.csv) · [tpot report](tpot.md) |
| ![Time per output token across concurrent requests](../charts/tpot-scaling.svg) tpot-scaling | Time per output token across concurrent requests. | [tpot-requests.csv](../data/tpot-requests.csv) · [tpot report](tpot.md) |
| ![Time per output token with drafting off and on](../charts/tpot-paired-mtp.svg) tpot-paired-mtp | Time per output token paired draft-off versus draft-on. | [tpot-summary.csv](../data/tpot-summary.csv) · [tpot report](tpot.md) |
| ![Wall throughput for Ollama and LocalAI with a fixed total token budget](../charts/scaling-equal-total.svg) scaling-equal-total | Wall throughput when 131,072 tokens is the whole server budget instead of a per-request limit. | [scaling-medians.csv](../data/scaling-medians.csv) · [scaling report](scaling.md) |

## Drafting (MTP)

| Chart | What it shows | Data · Report |
|---|---|---|
| ![HTTP TTFT (ms) by active streams, draft-off versus native MTP](../charts/drafting-fresh-ttft.svg) drafting-fresh-ttft | Fresh-prompt TTFT with drafting off versus native MTP on, by active streams. | [drafting-fresh-medians.csv](../data/drafting-fresh-medians.csv) · [results](results.md) |
| ![Per-user decode (tokens/s) by active streams, draft-off versus native MTP](../charts/drafting-fresh-decode.svg) drafting-fresh-decode | Fresh-prompt per-user decode rate, draft off versus on. | [drafting-fresh-medians.csv](../data/drafting-fresh-medians.csv) · [results](results.md) |
| ![Aggregate wall (tokens/s) by active streams, draft-off versus native MTP](../charts/drafting-fresh-wall.svg) drafting-fresh-wall | Fresh-prompt aggregate wall throughput, draft off versus on. | [drafting-fresh-medians.csv](../data/drafting-fresh-medians.csv) · [results](results.md) |
| ![Per-user decode rate with one active stream and eight configured slots](../charts/drafting-solo.svg) drafting-solo | Earlier repeated-prompt run: per-user decode rate with one active stream and eight slots. | [drafting.csv](../data/drafting.csv) · [drafting report](drafting.md) |
| ![Percent change in aggregate throughput when all slots are occupied](../charts/drafting-wall.svg) drafting-wall | Percent change in aggregate throughput with all slots occupied, draft off versus on. | [drafting.csv](../data/drafting.csv) · [drafting report](drafting.md) |
| ![Ollama HTTP time to first text with native MTP on and off at 131K context](../charts/ollama-mtp-ttft.svg) ollama-mtp-ttft | Ollama HTTP TTFT with native MTP on and off at 131K context. | [ollama-mtp.csv](../data/ollama-mtp.csv) · [ollama report](ollama.md) |
| ![Strata time to first native token ID with MTP off and on](../charts/strata-mtp-ttft.svg) strata-mtp-ttft | Strata latency from native request start to first output ID, MTP off versus on. | [strata-mtp.csv](../data/strata-mtp.csv) · [strata report](strata.md) |

## Workloads: queues, documents and mixed chats

| Chart | What it shows | Data · Report |
|---|---|---|
| ![Time to drain a burst of 64 simultaneous requests through eight slots](../charts/workloads-overload.svg) workloads-overload | Time to drain 64 simultaneous requests through eight slots; drain time ends at the last terminal response. | [workloads-overload.csv](../data/workloads-overload.csv) · [workload report](workloads.md) |
| ![First-text latency by document length on a warm single-slot server](../charts/workloads-long.svg) workloads-long | First-text latency by document length on a warm single-slot server. | [workloads-long.csv](../data/workloads-long.csv) · [workload report](workloads.md) |
| ![Worst streaming pause across eight chats, with and without a long document](../charts/workloads-mixed.svg) workloads-mixed | Worst streaming pause across eight chats, with and without a concurrent 32K-token document. | [workloads-mixed.csv](../data/workloads-mixed.csv) · [workload report](workloads.md) |
| ![Worst chat gap under adaptive and disabled LocalAI prefill budgets](../charts/workloads-budget-gap.svg) workloads-budget-gap | Worst chat gap under LocalAI's adaptive versus disabled prefill budgets. | [workloads-budget.csv](../data/workloads-budget.csv) · [workload report](workloads.md) |
| ![Document time to first text under the same two LocalAI prefill budgets](../charts/workloads-budget-ttft.svg) workloads-budget-ttft | Document time to first text under the same two LocalAI prefill budgets. | [workloads-budget.csv](../data/workloads-budget.csv) · [workload report](workloads.md) |

## Capacity under KV pressure and load

| Chart | What it shows | Data · Report |
|---|---|---|
| ![Requests reaching their output cap under KV pressure](../charts/paged-capacity.svg) paged-capacity | Requests reaching their requested output length under KV pressure, LocalAI paging off versus on. | [paged-counts.csv](../data/paged-counts.csv) · [capacity report](paged-capacity.md) |
| ![Requests reaching their requested output length](../charts/ollama-workloads-at-cap.svg) ollama-workloads-at-cap | Ollama requests reaching their requested output length under load. | [ollama-workloads-requests.csv](../data/ollama-workloads-requests.csv) · [ollama workloads report](ollama-workloads.md) |
| ![Ollama p95 time to first text](../charts/ollama-workloads-ttft.svg) ollama-workloads-ttft | Ollama p95 time to first text under load. | [ollama-workloads-requests.csv](../data/ollama-workloads-requests.csv) · [ollama workloads report](ollama-workloads.md) |
| ![Strata requests completed and rejected](../charts/strata-workloads-status.svg) strata-workloads-status | Strata explicit-slot admission: requests completed versus rejected per trial. | [strata-workloads.csv](../data/strata-workloads.csv) · [strata workloads report](strata-workloads.md) |
| ![Trace request outcomes by cell, excluding warmups and probes](../charts/strata-capacity.svg) strata-capacity | Strata native fixed-sequence-limit outcomes by cell, excluding warmups and probes. | [strata-capacity-cells.csv](../data/strata-capacity-cells.csv) · [strata capacity report](strata-capacity.md) |

## Historical: repeated prompts, not fresh comparisons

| Chart | What it shows | Data · Report |
|---|---|---|
| ![Historical repeated-prompt wall throughput of the three HTTP servers](../charts/scaling-historical.svg) scaling-historical | Historical repeated-prompt wall throughput of the three HTTP servers; kept separate from fresh-prompt results. | [scaling-bursts.csv](../data/scaling-bursts.csv) · [scaling report](scaling.md) |
| ![Historical native Strata throughput at one to 32 streams](../charts/strata.svg) strata | Strata's original replay at a 2,048-token context with repeated prompts and session reuse. | [strata.csv](../data/strata.csv) · [strata report](strata.md) |
| ![Historical HTTP throughput alongside Strata's native repeated-prompt replay](../charts/scaling-four-engines.svg) scaling-four-engines | Historical HTTP throughput alongside Strata's native replay; a cross-protocol overview, not another experiment. | [scaling-medians.csv](../data/scaling-medians.csv) · [strata report](strata.md) |