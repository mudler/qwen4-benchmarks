# GB10 gather follow-up

Use the full experiment setup in the [expert replay instructions](README.md), including the matching unpublished patches and all three original timing rounds. Keep the same working directory. Copy the concurrent prompts, check their hashes and continue with three more single-slot rounds and one fresh start per arm at each concurrency. Each server runs one warmup and three measured repetitions per length.

```sh
cp "$P"/pp512-p{4,8}-r*.jsonl .
grep -E -- '-p(4|8)-' "$H/workload.sha256" | grep pp512 | sha256sum -c -
for phase in 4 5 6 p4 p8; do bash qualify.sh "$phase"; done
(source arm.sh mixed-gather && python3 guard.py probe python3 probe.py)
python3 "$H/experts/qualify.py" --raw . --out results/gather
```

The diagnostic starts a separate process with gather enabled, model warmup disabled and CUDA graphs disabled. Its one-token prompt requests 128 outputs. A 4,096-token prompt follows as a positive control for the first-dispatch marker and kernel counter. Both requests ignore EOS. This diagnostic records no performance measurements.

To recompute summaries from the published timings, point `--out` at a directory containing a copy of the gather follow-up `timings.jsonl` and omit `--raw`. Use Python 3.11 or later. Each contrast reports gather divided by its reference. The parser pairs requests within each trial, takes the median ratio and then reports the median of those trial medians. In concurrent summaries, prefill, decode and TTFT are medians across all measured requests. Throughput is the median across measured bursts. For burst throughput the parser pairs whole bursts and divides all generated tokens by the interval from the first request start to the last completion. The parser omits a comparison if any measured request has a flagged output, token count mismatch or cache reuse. Only single-slot comparisons have six independent starts.
