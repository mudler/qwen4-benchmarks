# A small prefill gain from the RTX 5090 Q5_K down projection

After [direct packing](rtx5090-direct.md), the next experiment kept the same expert routing and changed the CUDA kernel that applies the Q5_K down weights. A 16,384-token prompt spent about 14 ms less in those kernels. In separate runs without profiling, median prefill throughput rose 1.39% and overall output rose 1.18%.

Both servers used [LocalAI eddf425e](https://github.com/mudler/LocalAI/commit/eddf425eef756691fc656e743d13876649e1b37f) with [llama.cpp 467be7e2](https://github.com/ggml-org/llama.cpp/commit/467be7e230bcba3ba9464fd6b3e594b3c6ed1beb) and the WhiskyAKM mixed NVFP4 model. The candidate adds the [specialized kernel](../harness/experts-dec15/down.diff) on 170-SM discrete SM120 GPUs. It also includes the [188-SM selector](pro6000.md), which leaves the 170-SM device check unchanged. This test measures the backend with llama-server.

[LocalAI 16714e5e](https://github.com/mudler/LocalAI/commit/16714e5e468e4a9b4dcd6c42c61d0067e1afc57b) shipped the same kernel and selector. The prepared CUDA source files matched the tested candidate byte for byte.

## Independent comparison

The original kernel routes columns in tiles of 64. The candidate keeps those tiles, finishes both Q5_K blocks in one thread block and uses 32-column arithmetic for tails with 1 to 32 columns. Separate CUDA profiles confirmed 78 down launches at 4,096 tokens and 312 at 16,384 in each build. Summed down kernel time changed from 22.72 to 19.23 ms and 91.11 to 77.04 ms respectively, one profiled repetition per length.

The table reports median paired changes for 128 output tokens per stream. Lower time to first text is better. Rates in the second column are separate arm medians.

| Input tokens | Prefill tokens/s | Prefill change | First text | Decode | Overall output |
| ---: | --- | ---: | ---: | ---: | ---: |
| 4,096 | 14,672 → 14,937 | +0.75% | −0.51% | +0.09% | +0.29% |
| 16,384 | 16,335 → 16,555 | +1.39% | −1.44% | +0.27% | +1.18% |

Prefill improved in 10 of 12 comparisons at each length across four launch pairs. The fourth original pair had disk reads in both attempts on the baseline, so a fifth pair replaced it. Including all five final pairs gives +0.56% and +1.42% for prefill.

We also ran six paired bursts per stream count with 512-token inputs. Overall output changed by +1.12% at four streams and +1.32% at eight. Three eight-stream launches needed retries for disk reads, including one with CPU contention and swap. Comparing all nine bursts with matching attempt numbers gives +1.40%. These concurrent runs had no kernel trace, so the changes cannot be attributed to this kernel.

Both settings passed all eight operator cases. Ordered checks matched 3,584 greedy and 3,584 seeded token IDs. Independent responses matched in all 40 single-stream comparisons, 9 of 32 at four streams and 6 of 64 at eight. Counts include standard warmups and exclude extra warmups.

## How we chose the kernel

A separate [pilot](../data/q5-down/pilot) compared four modes of one experimental binary. Each number below is the median summed time over 312 down launches in two profiled repetitions at 16,384 input tokens.

| Mode | Work per tile | Down kernel time |
| ---: | --- | ---: |
| 0 | Existing generic kernel | 90.639 ms |
| 1 | Fixed K, 64 columns | 86.267 ms |
| 2 | Fixed K, row-first order | 101.366 ms |
| 3 | Fixed K, 32 columns for short tails | 77.063 ms |

Modes 0 and 3 had disk reads during profiling, and mode 0 also had sampled swap. These profiles guided selection only. In separate uninstrumented comparisons against mode 0, mode 3 changed prefill by +0.01% at 4,096 tokens and +0.63% at 16,384. All 32 single-stream responses matched. At four streams, only one clean launch pair remained. Overall output changed by −0.70% over its three bursts and −1.73% including both final attempts. The pilot stopped before eight streams. It contributes no measurements to the independent comparison.

[Independent measurements](../data/q5-down/down) · [Settings and replay](../harness/experts-dec15/README.md)
