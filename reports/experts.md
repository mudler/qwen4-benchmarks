# Qwen4 routed expert tests

The [Basalt comparison](basalt.md) changed the weights and runtime together. These tests keep the standalone llama-server and vary one setting at a time. The original trials serve one stream. The [GB10 follow-up](#gb10-gather-follow-up) also tests four and eight streams. All trials use a 32,768-token context with drafting disabled. The batch and microbatch limits are both 2,048 tokens.

**Mixed** uses the [original GGUF](../harness/extended/rtx5090/nvfp4/README.md) with NVFP4 gate and up projections and Q5_K down projections. **NVFP4 down** converts only the routed down projections to NVFP4. The converter starts from decoded Q5_K weights. Basalt calibrates its own pack from BF16 weights.

The original tables show tokens/s at three prompt lengths. Each cell gives the median of nine requests across three process starts, excluding warmup. Decode covers the 127 tokens after the first token. **Text matches** counts identical outputs across all three lengths. Compare the disabled build with the public build, then each switch with the disabled build on the same weights.

## RTX 5090

| Weights | Setting | 512 prefill | 4,096 prefill | 16,384 prefill | 16,384 decode | Text matches |
|---|---|---:|---:|---:|---:|---:|
| Mixed | Public build | 7,714 | 13,943 | 15,522 | 205.57 | — |
| Mixed | All switches off | 7,899 | 14,028 | 15,507 | 204.66 | 27/27 |
| Mixed | Reuse routes | 7,859 | 14,119 | 15,512 | 205.93 | 27/27 |
| Mixed | Gather by token | 7,893 | 14,129 | 15,535 | 206.02 | 27/27 |
| NVFP4 down | Public build | 8,207 | 14,410 | 16,068 | 193.77 | — |
| NVFP4 down | All switches off | 7,855 | 14,606 | 16,015 | 197.22 | 27/27 |
| NVFP4 down | Reuse routes | 8,193 | 14,442 | 16,177 | 196.75 | 27/27 |
| NVFP4 down | Gather by token | 7,313 | 14,579 | 16,045 | 197.26 | 27/27 |
| NVFP4 down | Round to BF16 | 8,108 | 14,515 | 16,013 | 196.55 | 0/27 |

[Request records](../data/extended/experts/rtx5090/timings.jsonl) · [All medians](../data/extended/experts/rtx5090/summary.csv) · [Paired comparisons](../data/extended/experts/rtx5090/contrasts.csv)

At 16,384 tokens, converting the down projections increased paired prefill by 3.45% on the public build. Paired decode fell 5.76%. All 27 measured responses changed. The GPU model buffer fell from 20,829.69 to 19,549.73 MiB. The converted model used the same batch limits and embedding placement.

With the converted weights, route reuse gained 1.01% in paired prefill at 16,384 tokens. Gathering and BF16 rounding each changed the rate by less than 0.2%. The 512-token results varied more. For example, gathering with the converted weights ranged from 6,525 to 8,194 tokens/s. The small differences here do not establish a general speedup.

The [separate traces](../data/extended/experts/rtx5090/trace.csv) recorded 78 route hits per 4,096-token request with the converted weights and zero with the mixed weights. Rounding produced 78 BF16 packing launches per request. The gather switch logged activation during startup. The trace cannot show how much time each kernel took.

## GB10

| Weights | Setting | 512 prefill | 4,096 prefill | 16,384 prefill | 16,384 decode | Text matches |
|---|---|---:|---:|---:|---:|---:|
| Mixed | Public build | 1,864 | 2,605 | 2,664 | 57.49 | — |
| Mixed | All switches off | 1,888 | 2,615 | 2,674 | 57.63 | 27/27 |
| Mixed | Reuse routes | 1,895 | 2,614 | 2,675 | 57.14 | 27/27 |
| Mixed | Gather by token | 1,929 | 2,726 | 2,787 | 57.16 | 27/27 |
| NVFP4 down | Public build | 1,920 | 2,692 | 2,755 | 56.76 | — |
| NVFP4 down | All switches off | 1,946 | 2,698 | 2,750 | 57.01 | 27/27 |
| NVFP4 down | Reuse routes | 1,952 | 2,696 | 2,754 | 56.90 | 27/27 |
| NVFP4 down | Gather by token | 2,021 | 2,822 | 2,887 | 56.90 | 27/27 |
| NVFP4 down | Round to BF16 | 1,949 | 2,698 | 2,754 | 56.79 | 0/27 |

[Request records](../data/extended/experts/gb10/timings.jsonl) · [All medians](../data/extended/experts/gb10/summary.csv) · [Paired comparisons](../data/extended/experts/gb10/contrasts.csv)

Gathering by token raised paired prefill at 16,384 tokens by 4.17% with mixed weights and 4.95% with converted weights. At 4,096 tokens the gains were 4.16% and 4.72%. Both comparisons use the disabled build on the same weights. All 54 measured outputs matched their controls.

Decode varied across starts. With mixed weights and 16,384 tokens, the paired gather ratios were 0.998, 0.999 and 0.762. The third start also lost about 25% at both shorter lengths. All three starts passed the load checks. The median hides this slowdown, and the measurements do not identify its cause.

On the public build, converting the down projections increased 16,384-token paired prefill by 3.18% and reduced decode by 1.67%. All 27 outputs changed. The [dispatch traces](../data/extended/experts/gb10/trace.csv) recorded 78 route hits per converted request and zero on mixed weights. In a separate temperature 0.7 probe, the mixed control, reuse and gather runs returned the same loop of 103 identical characters. The greedy timing requests passed the repetition checks.

[GB10 hardware and toolchain](../data/extended/experts/gb10/metadata.txt) · [Build hashes](../data/extended/experts/gb10/files.sha256)

### GB10 gather follow-up

We repeated the mixed-weight comparison with the public build, the experimental build with all switches off and the same build with gather enabled. The six starts include the original three. Each start used a warmup and three measured prompts at each length. All 54 measured gather outputs matched both controls.

The table reports the median change from the disabled build. We paired the same prompts within each start and then took the median of the six start medians. A negative time to first token (TTFT) change means the first token arrived sooner. Total throughput includes prefill.

| Prompt tokens | Prefill | TTFT | Decode | Total throughput |
|---:|---:|---:|---:|---:|
| 512 | +2.88% | −3.17% | −0.67% | −0.09% |
| 4,096 | +4.26% | −4.06% | −0.42% | +1.35% |
| 16,384 | +4.45% | −4.01% | −0.21% | +3.23% |

At 16,384 tokens, gather raised prefill in all six starts, with gains from 3.81% to 4.76%. The third start lost 23.84% in decode and 5.39% in total throughput. In starts four through six the largest decode loss at this length was 1.62%. The cause of the third run's slowdown remains unknown.

At four and eight streams, each setting had one fresh process and three measured bursts of 512-token prompts. Total throughput changed by +0.26% and +1.51% relative to the disabled build, or −3.02% and +2.39% relative to the public build. These are paired burst changes. One start per setting gives little information about variability.

| Streams | Public tokens/s | Disabled tokens/s | Gather tokens/s | Gather matches disabled | Gather matches public | Disabled matches public |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 120.88 | 116.93 | 117.23 | 5/12 | 0/12 | 3/12 |
| 8 | 152.39 | 152.18 | 156.52 | 4/24 | 2/24 | 2/24 |

The two controls often returned different text under concurrency. These results cannot establish numerical equivalence or isolate the effect of gather on output.

A [separate dispatch check](../data/extended/experts/gb10/gather/probe.json) disabled model warmup and CUDA graphs. A one-token prompt followed by 128 generated tokens triggered neither the gather marker nor its scatter kernel. A 4,096-token prompt followed by 128 generated tokens triggered the marker once and the kernel 78 times. This checks which path ran in those requests. It does not rule out other effects on timing.

[Request records](../data/extended/experts/gb10/gather/timings.jsonl) · [Medians](../data/extended/experts/gb10/gather/summary.csv) · [Paired changes by start](../data/extended/experts/gb10/gather/contrasts.csv) · [Replay](../harness/extended/experts/qualify.md)

## Output checks

The [RTX 5090](../data/extended/experts/rtx5090/quality.csv) and [GB10](../data/extended/experts/gb10/quality.csv) runs each scored 4,092 next-token positions from the same passage. The table gives perplexity for the test run, mean KL divergence from the reference distribution in nats, and agreement on the most probable token.

| GPU | Reference | Test | Perplexity | Mean KL | Top token agrees |
|---|---|---|---:|---:|---:|
| RTX 5090 | Mixed | Mixed | 2.9683 | 0.0000 | 100% |
| RTX 5090 | Mixed | NVFP4 down | 2.9998 | 0.1430 | 88.807% |
| RTX 5090 | NVFP4 down | NVFP4 down | 2.9998 | 0.0000 | 100% |
| RTX 5090 | NVFP4 down | NVFP4 down with BF16 rounding | 3.0423 | 0.1401 | 88.465% |
| GB10 | Mixed | Mixed | 2.9475 | 0.0000 | 100% |
| GB10 | Mixed | NVFP4 down | 3.0516 | 0.1471 | 87.879% |
| GB10 | NVFP4 down | NVFP4 down | 3.0516 | 0.0000 | 100% |
| GB10 | NVFP4 down | NVFP4 down with BF16 rounding | 3.0179 | 0.1343 | 89.101% |

The BF16 switch rounds the input to the down projection before packing it into FP4. It changed every measured response without a measurable prefill gain. The two identity checks used compressed reference log probabilities, which can introduce small differences. This passage cannot establish general model quality.

The operator tests passed all 20 cases in each mode on [RTX 5090](../data/extended/experts/rtx5090/checks.csv) and [GB10](../data/extended/experts/gb10/checks.csv). A separate test changed the expert assignments between passes and included skipped rows. With route reuse or gathering, the raw output matched the disabled build. Those checks cover specific inputs. They cannot establish exactness for every model.

## Reproduction limits

The [replay instructions](../harness/extended/experts/README.md) cover the public build, weight conversion, and summary calculations. Independent conversions on both devices produced byte-identical GGUF files. The [tensor hashes](../data/extended/experts/rtx5090/payloads.csv) show 40 changed projections, 40 new scale tensors, and 1,064 unchanged payloads. The [conversion](../data/extended/experts/rtx5090/conversion.txt) had 9.48% relative L2 error against the decoded Q5_K down weights.

The [experimental patches and tests](../harness/extended/experts/experimental.sha256) have published hashes only. Rebuilding the experimental binary requires those files. The [build hashes](../data/extended/experts/rtx5090/files.sha256) distinguish the public and experimental CUDA libraries. [Hardware and toolchain details](../data/extended/experts/rtx5090/metadata.txt) include both model hashes.
