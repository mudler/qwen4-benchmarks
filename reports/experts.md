# Qwen4 routed expert tests

The [Basalt comparison](basalt.md) changed the weights and runtime together. These tests keep the standalone llama-server and vary one setting at a time. Each process serves one stream with a 32,768-token context and drafting disabled. The batch and microbatch limits are both 2,048 tokens.

**Mixed** uses the [original GGUF](../harness/extended/rtx5090/nvfp4/README.md) with NVFP4 gate and up projections and Q5_K down projections. **NVFP4 down** converts only the routed down projections to NVFP4. The converter starts from decoded Q5_K weights. Basalt calibrates its own pack from BF16 weights.

The tables show tokens/s at three prompt lengths. Each cell gives the median of nine requests across three process starts, excluding warmup. Decode covers the 127 tokens after the first token. **Text matches** counts identical outputs across all three lengths. Compare the disabled build with the public build, then each switch with the disabled build on the same weights.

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

## Output checks

The [quality test](../data/extended/experts/rtx5090/quality.csv) scored 4,092 next-token positions from one passage on the RTX 5090. The table gives perplexity for the test run, mean KL divergence from the reference distribution in nats, and agreement on the most probable token.

| Reference | Test | Perplexity | Mean KL | Top token agrees |
|---|---|---:|---:|---:|
| Mixed | Mixed | 2.9683 | 0.0000 | 100% |
| Mixed | NVFP4 down | 2.9998 | 0.1430 | 88.807% |
| NVFP4 down | NVFP4 down | 2.9998 | 0.0000 | 100% |
| NVFP4 down | NVFP4 down with BF16 rounding | 3.0423 | 0.1401 | 88.465% |

The BF16 switch rounds the input to the down projection before packing it into FP4. It changed every measured response without a measurable prefill gain. The two identity checks used compressed reference log probabilities, which can introduce small differences. This passage cannot establish general model quality.

The [operator tests](../data/extended/experts/rtx5090/checks.csv) passed all 20 cases in each mode. A separate test changed the expert assignments between passes and included skipped rows. With route reuse or gathering, the raw output matched the disabled build. Those checks cover specific inputs. They cannot establish exactness for every model.

## Reproduction limits

The [replay instructions](../harness/extended/experts/README.md) cover the public build, weight conversion, and summary calculations. The [tensor hashes](../data/extended/experts/rtx5090/payloads.csv) show 40 changed projections, 40 new scale tensors, and 1,064 unchanged payloads. The [conversion](../data/extended/experts/rtx5090/conversion.txt) had 9.48% relative L2 error against the decoded Q5_K down weights.

The [experimental patches and tests](../harness/extended/experts/experimental.sha256) have published hashes only. Rebuilding the experimental binary requires those files. The [build hashes](../data/extended/experts/rtx5090/files.sha256) distinguish the public and experimental CUDA libraries. [Hardware and toolchain details](../data/extended/experts/rtx5090/metadata.txt) include both model hashes.
