# Native Strata: fixed sequence limits under capacity pressure

Strata admitted every 4,096-ID input at a 4,352-token limit, but none produced the requested 256 output IDs. At 3,128 tokens per slot the same P32 inputs were rejected whole. **No admitted trace input was shortened.** An input rejection, a shortened output and a truncated input are different outcomes.

| Cell (three reps) | Actual slots × runtime limit | Mixer arena (MiB) | Admitted / offered | At requested cap | Length below cap / early stop | Context / occupied-slot rejects |
|---|---:|---:|---:|---:|---:|---:|
| 4k-fit-P1 | 1 × 4,352 | 436.2 | 3/3 | 0 | 3 / 0 | 0 / 0 |
| 4k-fit-P16 | 16 × 4,352 | 2877.0 | 48/48 | 0 | 39 / 9 | 0 / 0 |
| 4k-fit-P32 | 32 × 4,352 | 5328.7 | 96/96 | 0 | 93 / 3 | 0 / 0 |
| 4k-pressure-P32 | 32 × 3,128 | 4512.8 | 0/96 | 0 | 0 / 0 | 96 / 0 |
| overload-100k | 16 × 6,256 | 3513.7 | 48/96 | 0 | 48 / 0 | 0 / 48 |
| recovery-16k | 16 × 1,024 | 1764.2 | 0/48 | 0 | 0 / 0 | 48 / 0 |

![Trace request outcomes by cell, excluding warmups and probes](../charts/strata-capacity.svg)

**Why outputs fell short.** The pinned native engine reserves one position in its generation bound (`max_ctx − input_ids − 1`). At 4,352 that leaves 255 IDs after a 4,096-ID prompt. At 6,256, admitted overload prompts of 6,004 or 6,005 IDs ended at 251 or 250, not the requested 1,024. The table separates native `length` from `stop`: the reference HTTP client requests `ignore_eos`, whereas this native run allows EOS. A clean terminal does not imply a full-cap answer. Engine input counts matched native offered counts on every admission, with zero reported reuse. Rejected inputs have no ingestion measurement.

**Admission and probes.** At overload, 32 commands targeted 16 slots cyclically without waiting for a free slot: 16 finished and 16 received `BGEN: no such free slot` per repetition. This is not a backend wait queue. At recovery, all 16 prompts (1,504–1,505 IDs) exceeded 1,024 and were refused. On the same engine after drain, the exact four-ID probe emitted eight of eight requested IDs in **all three overload and all three recovery repetitions**. This demonstrates availability, not preemption, eviction or resumption.

**What was matched.** Same six-cell protocol, raw prompts, arrival offsets, requested caps, `hello` warmup and post-drain probes; three fresh engine starts per cell. All trace commands were due at zero. A writer sent prebuilt commands without waiting for replies while a separate reader drained native events. One stdin pipe serializes bytes, not request completion; measured flush spreads are in the CSV. P1 used `GEN`; multi-slot traces used `BGEN`. No clipping, retry, smaller context or client-side slot queue. Greedy, seed 1, speculation and Loop off.

The runtime emitted `READY` at each requested per-sequence limit; the mixer allocation log confirmed each slot count and arena size. The nominal limit products for pressure and overload are **100,096**, not a shared 100,000-token pool; recovery is 16,384. Mixer arena bytes are not a count of physical KV cells. Independently allocated KV cells, a shared-pool policy and equivalent preemption were **not verified**. These native Balanced + Q8_0 PLE weights and token-ID protocol differ from the GGUF/HTTP reference; compare capacity outcomes, not equal-work throughput.

**Data:** [per-repetition cells and probes](../data/strata-capacity-cells.csv) · [per-request native counts and outcomes](../data/strata-capacity-requests.csv). Probe latency in the cell file is from trace drain through probe terminal. Trace results in the table exclude warmups and probes.

**Provenance:** Strata v0.2.28 ARM64 feed, Qwen4 Balanced at `e41f3637798568c4e0f7844bf14c217bbbe0f69e`; model, PLE, tokenizer, engine and source trace manifests checked. DGX Spark job `491ac00e-fda3-44fc-9891-103308f1e970`, evidence bundle `strata-capacity.FkoPxZ`. A 90-GiB available-memory gate and per-cell deadline preceded timing. An injected-failure test returned nonzero with 18 failed cells; the real wrapper reported zero failures across 18 invocations.
