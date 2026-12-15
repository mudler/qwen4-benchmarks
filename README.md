# Qwen4-35B-A3B serving benchmarks

[**RTX 5090**](#rtx-5090) · [**GB10**](#gb10) · [**Thor**](#thor) · [**Drafting across engines**](reports/drafting.md) · [**RTX 5090 drafting**](#rtx-5090-single-stream-decode-with-and-without-drafting) · [**GB10 drafting**](#gb10-single-stream-decode-with-and-without-drafting) · [**35-cell paged serving**](reports/paged.md) · [**Where Basalt gained time**](reports/basalt.md) · [**CUDA patch decisions**](reports/extended.md#cuda-patch-decisions) · [Comparison limits](reports/extended.md#limits-on-comparisons) · [Technical appendix](reports/extended.md#technical-appendix)

[**December 14 CUDA tests**](reports/cuda-dec14.md) compare Qwen4 prompt processing, greedy decoding, automatic Q8_0 placement and short bursts with drafting. These separate tests include the A100 and report load time and output differences.

[**RTX 5090 direct packing test**](reports/rtx5090-direct.md) checks two LocalAI revisions. The candidate improved single-stream prefill. Separate four- and eight-stream traces showed no direct packing launches.

[**GB10 direct packing holdout**](reports/gb10-holdout.md) checks the updated kernel with masked experts. It cut first-token latency in all 24 single-stream pairs. The four-stream control took longer to return its first token.

[**GB10 direct packing experiment**](reports/gb10-direct.md) measures a prototype on mixed NVFP4 weights. It reduced time to first token at 4K and 16K. Decode slowed slightly.

**Single-stream decode** appears in bold. It measures tokens/s after the first token.
The 512, 4,096 and 16,384 columns give prompt lengths in tokens. Prefill uses tokens/s. TTFT measures time to first token in milliseconds.

Each stream requests 128 output tokens. The drafting tables pair MTP with an off control.
Original Basalt results were measured with drafting disabled.
The tables show medians across three bursts after warmup.
Context shows the configured limit in tokens. Stock llama.cpp and LocalAI share one pool across slots.
Ollama and Basalt set the limit per slot. Strata and PolyStrata report a maximum without specifying how streams share it.

Compare runs with the same weights, interface and memory placement. Native engines receive token IDs directly.
HTTP requests include text processing. Different settings and output text limit comparisons.

**Four and eight streams** show total output tokens/s, including prefill, with 512 prompt tokens per stream.

A dash means no measurement. **excluded** means the scenario failed the work or output checks. **n/a** means a metric was unavailable. Select an engine for request counts and charts.

APEX means I-Balanced v2 GGUF. Strata uses its Balanced pack with a Q8_0 embedding table. Basalt uses NVFP4. The Strata and Basalt serving commands used here require native model packs and cannot load the full Q8_0 GGUF. [Routed expert precision and embedding formats](reports/quantization.md)

## RTX 5090

### RTX 5090 drafting at one, four and eight streams

Each request uses 512 prompt tokens, a 128-token output limit and a 32,768-token context setting.
One stream shows decode tokens/s. Four and eight show total output tokens/s including prefill.
MTP uses multi-token prediction. A dash means no verified result. Strata supports MTP at one stream only.

| Engine · weights | 1 off | 1 MTP | 4 off | 4 MTP | 8 off | 8 MTP |
|---|---:|---:|---:|---:|---:|---:|
| llama.cpp · APEX | 225.05 | 341.93 | 404.83 | 433.13 | 501.69 | 470.08 |
| LocalAI · APEX | 240.33 | 369.72 | 455.15 | 470.20 | 575.84 | 495.55 |
| Ollama · APEX | 171.06 | 177.52 | 201.60 | 236.17 | 172.39 | 85.59 |
| PolyStrata · APEX | 143.28 | 169.10 | 348.87 | 303.90 | 553.57 | 518.66 |
| Strata · Balanced | 165.93 | 196.98 | 236.22 | unsupported | 253.47 | unsupported |
| Basalt · NVFP4 | 333.33 | 517.95 | 606.09 | 669.55 | 815.97 | 816.33 |
| llama.cpp · Q8_0 | 33.41 | 41.01 | 45.69 | 39.33 | 77.17 | 132.64 |
| LocalAI · Q8_0 | 74.96 | 100.50 | 71.33 | 97.19 | 69.11 | 125.13 |
| Ollama · Q8_0 | 25.60 | 25.75 | 50.15 | 54.27 | 63.61 | 39.08 |
| PolyStrata · Q8_0 | 115.19 | 192.35 | 206.96 | 212.78 | 312.82 | 291.35 |

With Q8_0, llama.cpp and LocalAI requested CPU expert layers in both modes (9 at 1 stream, 11 at 4 streams, 11 at 8 streams). Guest CPU steal varied across runs.

[Draft counts, text matches, long prompts and exclusions](reports/drafting.md#rtx-5090)

### RTX 5090 single-stream decode with and without drafting

This separate APEX test uses one slot, a **32,768-token context** and 128 output tokens.
MTP uses the model’s multi-token prediction head. Each rate is the median of three prompts repeated across three trials.
On each server, only 3 of 27 outputs matched the same prompt and trial without MTP. Different text can affect decode speed.
The patched server runs llama.cpp with LocalAI patches directly, without the LocalAI API.

| Server | Prompt tokens | No drafting (tok/s) | MTP (tok/s) | Accepted / proposed | Text matches |
|---|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 240.385 | 368.342 | 756 / 1,137 | 3 / 9 |
| Patched llama.cpp | 4,096 | 233.231 | 279.331 | 666 / 1,413 | 0 / 9 |
| Patched llama.cpp | 16,384 | 229.167 | 334.596 | 735 / 1,212 | 0 / 9 |
| Stock llama.cpp | 512 | 224.851 | 342.009 | 756 / 1,137 | 3 / 9 |
| Stock llama.cpp | 4,096 | 218.560 | 251.141 | 666 / 1,413 | 0 / 9 |
| Stock llama.cpp | 16,384 | 213.606 | 303.756 | 735 / 1,212 | 0 / 9 |

[Server settings and output checks](harness/draft/README.md) · [Measurements](data/draft/summary.csv)

### RTX 5090 APEX and native packs

Stock llama.cpp and LocalAI keep the per-layer embedding table (PLE) in host RAM and all experts on the GPU.
Ollama reads the PLE on demand. Strata reads it from disk. Basalt requests RAM. PolyStrata maps the file and its 512-token prefill varied across runs.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#rtx5090-apex-i-balanced-v2-ple-ram-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>225.50</b><br>5,757.60<br>107.48 | <b>217.69</b><br>12,236.66<br>376.34 | <b>212.77</b><br>13,658.94<br>1,321.84 | 405.03 | 496.43 |
| [LocalAI](reports/extended.md#rtx5090-apex-i-balanced-v2-ple-ram-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>244.71</b><br>7,143.85<br>91.43 | <b>237.29</b><br>12,401.97<br>370.79 | <b>231.12</b><br>13,690.87<br>1,326.78 | 463.22 | 598.43 |
| [Ollama](reports/extended.md#rtx5090-apex-i-balanced-v2-off-generate) | APEX<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>171.70</b><br>842.07<br>709.60 | <b>160.47</b><br>1,148.43<br>3,849.70 | <b>174.23</b><br>1,708.94<br>9,601.49 | 230.14 | 194.30 |
| [Strata](reports/extended.md#rtx5090-balanced-ple-q8-0-off-native) | Balanced<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>161.98</b><br>743.54<br>689.44 | <b>159.79</b><br>941.05<br>4,355.93 | <b>154.54</b><br>2,048.15<br>8,008.08 | 221.22 | 238.29 |
| [PolyStrata](reports/extended.md#rtx5090-apex-i-balanced-v2-off-native) | APEX<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>208.69</b><br>2,480.62<br>214.28 | <b>243.50</b><br>13,057.06<br>320.15 | <b>234.17</b><br>12,390.53<br>1,328.33 | 377.23 | 607.16 |
| [Basalt](reports/extended.md#rtx5090-nvfp4-off-native) | NVFP4 pack<br>native | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>332.38</b><br>8,037.68<br>68.32 | excluded | <b>319.61</b><br>39,651.50<br>420.42 | 606.20 | 819.71 |

[RTX 5090 APEX and native packs · 512-token chart](charts/extended/rtx5090-apex-i-balanced-v2-overview.svg) · [Patched standalone llama.cpp and other placements](reports/extended.md#rtx-5090-memory-placement-with-apex-i-balanced-v2)

<a name="rtx5090-q8-0-experts-ram-completions"></a>

### RTX 5090 Q8_0

Stock llama.cpp and LocalAI run nine expert layers on the CPU and read the PLE on demand.
CPU contention differed across runs. Ollama read from storage. PolyStrata cached some experts on the GPU.
See the [placement tests](reports/extended.md#rtx-5090-memory-placement-with-q8_0) before comparing speeds.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#rtx5090-q8-0-experts-ram-completions-details) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>20.92</b><br>771.85<br>680.44 | <b>26.63</b><br>1,132.41<br>3,653.82 | <b>30.44</b><br>2,076.13<br>8,008.33 | 50.34 | 82.28 |
| [LocalAI](reports/extended.md#rtx5090-q8-0-experts-ram-completions-details) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>76.98</b><br>812.23<br>649.15 | <b>77.30</b><br>1,115.61<br>3,712.03 | <b>73.73</b><br>2,060.00<br>8,072.15 | — | — |
| [Ollama](reports/extended.md#rtx5090-q8-0-off-generate) | Q8_0<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>21.48</b><br>464.34<br>1,139.07 | <b>24.47</b><br>819.97<br>5,060.89 | <b>23.66</b><br>1,120.75<br>14,642.45 | 42.58 | 60.28 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](reports/extended.md#rtx5090-q8-0-off-native) | Q8_0<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>115.92</b><br>752.72<br>683.81 | <b>147.59</b><br>902.18<br>4,548.33 | <b>119.19</b><br>2,139.94<br>7,733.41 | 206.86 | excluded |
| Basalt | — | — | — | — | — | — | — | — | — |

[RTX 5090 Q8_0 · 512-token chart](charts/extended/rtx5090-q8-0-overview.svg) · [Patched standalone llama.cpp and other placements](reports/extended.md#rtx-5090-memory-placement-with-q8_0)

### RTX 5090 NVFP4-GGUF

This GGUF mixes NVFP4 gate and up tensors with Q5_K down tensors and an IQ4_NL embedding table.
Where available, the Basalt row repeats the separate native pack from the first table.

[Why Basalt and LocalAI differ on long prompts and at eight streams](reports/basalt.md)

Stock llama.cpp and LocalAI keep the embedding table in host memory. Ollama reads it on demand.
PolyStrata prefill ranged from 2,144 to 7,805 tokens/s at 512 tokens with one stream.
Stock and patched llama.cpp both selected FP4 matrix multiplication during prefill. After the first token, the single-stream traces showed matrix-vector kernels with Q8_1 activations.
See the [model layout and launch commands](harness/extended/rtx5090/nvfp4/README.md).

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#rtx5090-nvfp4-gguf-ple-ram-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>199.98</b><br>7,752.88<br>83.73 | <b>195.24</b><br>14,062.22<br>327.78 | <b>189.88</b><br>15,430.90<br>1,170.16 | 406.39 | 501.95 |
| [LocalAI](reports/extended.md#rtx5090-nvfp4-gguf-ple-ram-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>217.76</b><br>7,946.61<br>82.14 | <b>209.26</b><br>14,180.37<br>326.41 | <b>207.78</b><br>15,561.72<br>1,160.28 | 436.66 | 591.16 |
| [Ollama](reports/extended.md#rtx5090-nvfp4-gguf-off-generate) | NVFP4-GGUF<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>164.70</b><br>1,406.39<br>370.48 | <b>157.45</b><br>1,867.16<br>2,206.26 | <b>155.25</b><br>2,291.43<br>7,183.51 | 185.53 | 383.13 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](reports/extended.md#rtx5090-nvfp4-gguf-off-native) | NVFP4-GGUF<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>232.69</b><br>7,664.67<br>69.93 | <b>228.23</b><br>14,654.74<br>282.67 | <b>227.68</b><br>14,631.18<br>1,121.36 | 407.74 | 606.13 |
| [Basalt](reports/extended.md#rtx5090-nvfp4-off-native) | NVFP4 pack<br>native | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>332.38</b><br>8,037.68<br>68.32 | excluded | <b>319.61</b><br>39,651.50<br>420.42 | 606.20 | 819.71 |

[RTX 5090 NVFP4-GGUF · 512-token chart](charts/extended/rtx5090-nvfp4-gguf-overview.svg)

## GB10

### GB10 drafting at one, four and eight streams

Each request uses 512 prompt tokens, a 128-token output limit and a 32,768-token context setting.
One stream shows decode tokens/s. Four and eight show total output tokens/s including prefill.
MTP uses multi-token prediction. A dash means no verified result. Strata supports MTP at one stream only.

| Engine · weights | 1 off | 1 MTP | 4 off | 4 MTP | 8 off | 8 MTP |
|---|---:|---:|---:|---:|---:|---:|
| llama.cpp · APEX | 58.19 | 83.86 | 110.63 | 124.53 | 138.49 | 142.53 |
| LocalAI · APEX | 63.57 | 91.11 | 114.95 | 124.85 | 148.62 | 145.21 |
| Ollama · APEX | 57.18 | 84.15 | 111.16 | 77.75 | 135.82 | 133.36 |
| PolyStrata · APEX | 56.12 | 90.26 | 104.92 | 124.70 | 140.02 | 154.09 |
| Strata · Balanced | 53.77 | 76.32 | 87.20 | unsupported | 86.24 | unsupported |
| Basalt · NVFP4 | 58.73 | 102.61 | 110.96 | 135.56 | 153.10 | 169.44 |
| llama.cpp · Q8_0 | 51.74 | 71.78 | 93.67 | 109.76 | 119.86 | 131.23 |
| LocalAI · Q8_0 | 54.76 | 74.80 | 98.14 | 111.45 | 131.21 | 135.86 |
| Ollama · Q8_0 | 50.51 | 75.97 | 98.35 | 112.29 | 119.24 | 132.58 |
| PolyStrata · Q8_0 | 42.53 | 75.48 | 90.92 | 86.62 | 113.35 | 99.98 |

[Draft counts, text matches, long prompts and exclusions](reports/drafting.md#gb10)

The CPU and GPU share 128 GB of memory.

### GB10 single-stream decode with and without drafting

A separate test used patched llama-server with APEX, one slot and a **16,384-token context**.
The server reported decode tokens/s for three runs per prompt and mode. The table shows medians.
Only the edit returned identical text across modes. The run records omit exact prompt lengths.

| Prompt | Output tokens | No drafting | MTP (auto) | DFlash2 (auto) |
|---|---:|---:|---:|---:|
| Prose | 256 | 62.1 | 67.5 | 70.1 |
| Code | 256 | 62.0 | 107.5 | 115.1 |
| Edit | 242 | 60.8 | 130.9 | 92.3 |

[Prompts, draft limits and ranges](reports/dflash2-drafting.md) · [Individual runs](data/dflash2-drafting/runs.csv)

The separate paged tests cover [no drafting](reports/paged.md#gb10-without-drafting) and [MTP](reports/paged.md#gb10-with-built-in-multi-token-prediction) with one run per case.

### GB10 APEX and native packs

PolyStrata expanded its expert cache from 75 to 5,497 entries during the one-stream series.
The prompt lengths therefore reflect different cache conditions. Both concurrent runs held all 10,240 experts.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#gb10-apex-i-balanced-v2-off-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>57.85</b><br>1,643.55<br>314.19 | <b>56.62</b><br>2,303.66<br>1,785.05 | <b>55.86</b><br>2,307.92<br>7,162.06 | 111.99 | 143.46 |
| [LocalAI](reports/extended.md#gb10-apex-i-balanced-v2-off-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>62.22</b><br>1,653.69<br>315.51 | <b>61.17</b><br>2,311.83<br>1,781.18 | <b>59.76</b><br>2,304.31<br>7,169.76 | 108.87 | 139.27 |
| [Ollama](reports/extended.md#gb10-apex-i-balanced-v2-off-generate) | APEX<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>48.29</b><br>1,610.34<br>324.91 | excluded | <b>54.98</b><br>2,257.14<br>7,297.36 | 111.35 | 136.49 |
| [Strata](reports/extended.md#gb10-balanced-ple-q8-0-off-native) | Balanced<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>53.80</b><br>1,514.34<br>340.21 | <b>52.99</b><br>1,623.79<br>2,527.17 | <b>52.47</b><br>1,597.66<br>10,268.16 | 87.81 | 81.95 |
| [PolyStrata](reports/extended.md#gb10-apex-i-balanced-v2-off-native) | APEX<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>35.51</b><br>1,111.59<br>502.01 | <b>40.41</b><br>1,737.43<br>2,513.91 | <b>45.81</b><br>1,731.63<br>10,387.93 | 101.37 | 139.58 |
| [Basalt](reports/extended.md#gb10-nvfp4-off-native) | NVFP4 pack<br>native | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>57.94</b><br>2,281.64<br>246.38 | excluded | <b>56.60</b><br>7,272.40<br>2,305.09 | 112.02 | 153.50 |

[GB10 APEX and native packs · 512-token chart](charts/extended/gb10-apex-i-balanced-v2-overview.svg)

### GB10 Q8_0

PolyStrata expanded its expert cache from 3,143 to 5,765 entries during the one-stream series.
All three prompt lengths include this startup period. The P4 and P8 servers held all 10,240 experts.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#gb10-q8-0-off-completions) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>51.58</b><br>1,468.22<br>351.07 | <b>51.25</b><br>2,248.97<br>1,826.64 | <b>50.11</b><br>2,255.33<br>7,326.35 | 94.86 | 124.06 |
| [LocalAI](reports/extended.md#gb10-q8-0-off-completions) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>54.16</b><br>1,475.38<br>353.99 | <b>53.43</b><br>2,277.68<br>1,807.47 | <b>52.43</b><br>2,259.50<br>7,320.32 | 92.59 | 121.50 |
| [Ollama](reports/extended.md#gb10-q8-0-off-generate) | Q8_0<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>51.21</b><br>1,447.17<br>361.01 | <b>50.73</b><br>2,198.81<br>1,875.52 | <b>49.82</b><br>2,211.04<br>7,446.30 | 93.44 | 121.36 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](reports/extended.md#gb10-q8-0-off-native) | Q8_0<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>41.94</b><br>1,133.50<br>468.09 | <b>43.24</b><br>1,609.11<br>2,668.49 | <b>43.21</b><br>1,441.80<br>12,395.91 | 92.51 | 119.70 |
| Basalt | — | — | — | — | — | — | — | — | — |

[GB10 Q8_0 · 512-token chart](charts/extended/gb10-q8-0-overview.svg)

### GB10 NVFP4-GGUF

This GGUF mixes NVFP4 gate and up tensors with Q5_K down tensors and an IQ4_NL embedding table.
Where available, the Basalt row repeats the separate native pack from the first table.

[How the Basalt comparison changes on GB10](reports/basalt.md#how-much-changes-on-gb10)

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#gb10-nvfp4-gguf-off-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>57.30</b><br>1,932.33<br>267.74 | <b>55.89</b><br>2,597.62<br>1,582.48 | <b>54.92</b><br>2,599.26<br>6,361.55 | 110.80 | 143.66 |
| [LocalAI](reports/extended.md#gb10-nvfp4-gguf-off-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>59.06</b><br>1,922.93<br>270.88 | <b>58.10</b><br>2,597.53<br>1,586.09 | <b>56.60</b><br>2,574.34<br>6,429.68 | 110.55 | 145.03 |
| [Ollama](reports/extended.md#gb10-nvfp4-gguf-off-generate) | NVFP4-GGUF<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>55.08</b><br>1,878.66<br>279.83 | <b>53.88</b><br>2,550.54<br>1,620.72 | <b>52.97</b><br>2,547.84<br>6,472.67 | 116.53 | 147.18 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](reports/extended.md#gb10-nvfp4-gguf-off-native) | NVFP4-GGUF<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>66.41</b><br>2,178.72<br>258.26 | <b>65.18</b><br>2,892.86<br>1,435.97 | <b>64.74</b><br>2,877.87<br>5,713.40 | 119.99 | 154.63 |
| [Basalt](reports/extended.md#gb10-nvfp4-off-native) | NVFP4 pack<br>native | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>57.94</b><br>2,281.64<br>246.38 | excluded | <b>56.60</b><br>7,272.40<br>2,305.09 | 112.02 | 153.50 |

[GB10 NVFP4-GGUF · 512-token chart](charts/extended/gb10-nvfp4-gguf-overview.svg)

## Thor

### Thor drafting at one, four and eight streams

Each request uses 512 prompt tokens, a 128-token output limit and a 32,768-token context setting.
One stream shows decode tokens/s. Four and eight show total output tokens/s including prefill.
MTP uses multi-token prediction. A dash means no verified result. Strata supports MTP at one stream only.

| Engine · weights | 1 off | 1 MTP | 4 off | 4 MTP | 8 off | 8 MTP |
|---|---:|---:|---:|---:|---:|---:|
| llama.cpp · APEX | 49.39 | 70.92 | 80.60 | 96.52 | 94.20 | 96.16 |
| LocalAI · APEX | 56.95 | 70.68 | 88.01 | 98.20 | 106.16 | 108.89 |
| Ollama · APEX | 48.79 | 76.74 | 82.71 | 94.83 | 97.97 | 91.83 |
| PolyStrata · APEX | 53.03 | 74.60 | 84.36 | 95.46 | 104.39 | 102.04 |
| Strata · Balanced | 41.56 | 41.93 | 54.95 | unsupported | 57.35 | unsupported |
| Basalt · NVFP4<br>unsupported on Thor | — | — | — | — | — | — |
| llama.cpp · Q8_0 | 41.48 | 59.78 | 73.98 | 90.24 | 92.01 | 97.72 |
| LocalAI · Q8_0 | 48.88 | 68.98 | 81.95 | 101.71 | 105.63 | 109.33 |
| Ollama · Q8_0 | 39.66 | 68.03 | 78.35 | 91.25 | 89.06 | 102.65 |
| PolyStrata · Q8_0 | 46.33 | 71.31 | 86.90 | 101.95 | 108.74 | 122.74 |

[Draft counts, text matches, long prompts and exclusions](reports/drafting.md#thor)

Strata reads its embedding table from disk. The Basalt release does not support Thor.

LocalAI and stock llama.cpp often returned different text even with one stream.
Check the [response hashes](reports/extended.md#limits-on-comparisons) before interpreting speed differences.

### Thor APEX and native packs

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#thor-apex-i-balanced-v2-off-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>49.30</b><br>906.48<br>567.43 | <b>48.59</b><br>1,168.96<br>3,510.69 | <b>47.03</b><br>1,136.27<br>14,458.31 | 82.31 | 96.35 |
| [LocalAI](reports/extended.md#thor-apex-i-balanced-v2-off-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>51.99</b><br>906.79<br>568.45 | <b>51.14</b><br>1,176.03<br>3,492.28 | <b>49.12</b><br>1,135.91<br>14,471.37 | 80.02 | 95.19 |
| [Ollama](reports/extended.md#thor-apex-i-balanced-v2-off-generate) | APEX<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>49.47</b><br>902.66<br>573.73 | excluded | <b>46.62</b><br>1,205.03<br>13,641.36 | 85.03 | 101.95 |
| [Strata](reports/extended.md#thor-balanced-ple-q8-0-off-native) | Balanced<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>42.27</b><br>828.61<br>619.34 | <b>41.62</b><br>905.17<br>4,529.43 | <b>41.68</b><br>895.67<br>18,306.86 | 54.89 | 57.39 |
| [PolyStrata](reports/extended.md#thor-apex-i-balanced-v2-off-native) | APEX<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>53.28</b><br>1,033.72<br>522.57 | <b>52.45</b><br>1,237.39<br>3,335.05 | <b>52.64</b><br>1,213.08<br>13,529.12 | 84.19 | 104.12 |
| Basalt | — | — | — | — | — | — | — | — | — |

[Thor APEX and native packs · 512-token chart](charts/extended/thor-apex-i-balanced-v2-overview.svg)

### Thor Q8_0

PolyStrata filled its expert cache during the 512-token test. TTFT includes that work.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#thor-q8-0-off-completions) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>42.99</b><br>935.69<br>548.91 | <b>42.62</b><br>1,261.33<br>3,253.33 | <b>40.93</b><br>1,223.04<br>13,441.61 | 73.14 | 92.36 |
| [LocalAI](reports/extended.md#thor-q8-0-off-completions) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>44.79</b><br>942.28<br>547.87 | <b>44.21</b><br>1,266.36<br>3,244.19 | <b>42.83</b><br>1,224.34<br>13,431.25 | 75.00 | 93.20 |
| [Ollama](reports/extended.md#thor-q8-0-off-generate) | Q8_0<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>42.58</b><br>932.06<br>555.49 | <b>42.41</b><br>1,331.49<br>3,088.18 | <b>41.11</b><br>1,301.64<br>12,630.66 | 76.02 | 94.63 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](reports/extended.md#thor-q8-0-off-native) | Q8_0<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>45.65</b><br>311.64<br>16,663.21 | <b>47.67</b><br>1,444.08<br>2,860.93 | <b>47.72</b><br>1,457.82<br>11,286.79 | 85.27 | 109.27 |
| Basalt | — | — | — | — | — | — | — | — | — |

[Thor Q8_0 · 512-token chart](charts/extended/thor-q8-0-overview.svg)

### Thor NVFP4-GGUF

This GGUF mixes NVFP4 gate and up tensors with Q5_K down tensors and an IQ4_NL embedding table.
Where available, the Basalt row repeats the separate native pack from the first table.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](reports/extended.md#thor-nvfp4-gguf-off-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>39.32</b><br>894.96<br>574.47 | <b>38.70</b><br>1,174.89<br>3,493.35 | <b>37.60</b><br>1,141.03<br>14,450.59 | 76.03 | 94.76 |
| [LocalAI](reports/extended.md#thor-nvfp4-gguf-off-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>42.09</b><br>937.68<br>550.37 | <b>41.83</b><br>1,175.59<br>3,491.42 | <b>40.37</b><br>1,143.56<br>14,374.52 | 74.86 | 94.29 |
| [Ollama](reports/extended.md#thor-nvfp4-gguf-off-generate) | NVFP4-GGUF<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>39.19</b><br>921.29<br>562.20 | <b>38.57</b><br>1,233.75<br>3,335.13 | <b>37.40</b><br>1,195.12<br>13,754.41 | 81.44 | 99.61 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](reports/extended.md#thor-nvfp4-gguf-off-native) | NVFP4-GGUF<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>57.75</b><br>706.89<br>750.23 | <b>56.40</b><br>1,008.22<br>4,087.82 | <b>56.09</b><br>982.48<br>16,699.35 | 74.28 | 85.12 |
| Basalt | — | — | — | — | — | — | — | — | — |

[Thor NVFP4-GGUF · 512-token chart](charts/extended/thor-nvfp4-gguf-overview.svg)

[Full report](reports/extended.md) · [Request records](data/extended/) · [Replay instructions](harness/extended/README.md)

## Historical GB10 smoke tests

The tables below cover the first smoke tests from December 2026.
Each configuration ran once. [Server settings](reports/settings.md) differ across engines, so these results cannot rank them.
The 512K snapshot includes llama.cpp and LocalAI. Rows marked `pending` were missing from this snapshot.

The 128K, 256K and 512K labels describe workload sizes. The [server configurations](data/servers.csv) show the actual context limits.
The slot counts vary with drafting mode. The DFlash2 tests below predate the [drafter fix](reports/dflash2-drafting.md).

| Workload | Stock and LocalAI shared pool (tokens) | Ollama tokens per slot | Strata maximum tokens |
|---|---:|---:|---:|
| 128K | 262,144 | 131,072 | 131,072 |
| 256K | 524,288 | 262,144 | 262,144 |
| 512K | 524,288 | — | — |

## In plain words

1. We tested how four programs that run AI language models answer requests. We call them engines.
2. The machine is one NVIDIA GB10 (DGX Spark class) with 128 GB of memory that the CPU and the GPU share.
3. The model is Qwen4-35B-A3B, a large language model. The engines are stock llama.cpp, LocalAI, Ollama and Strata.
4. Each engine got the same questions: one user alone, many users at once, very long prompts, and heavy load where the memory is too small for all the work.
5. Each engine ran up to three ways. "No drafting" is the plain way and the baseline.
6. "MTP" is built-in drafting: the model guesses the next few words with a small extra part of itself, and then checks the guesses in one step.
7. "DFlash2" is drafting with a second, small model that guesses the words. The main model checks them.
8. Every test ran once (n=1). The numbers show that the setup works and how big the values are. They cannot tell which engine is better, and this page does not say so.
9. The high-load results are in [High load and paged serving](#high-load-and-paged-serving) below, and in the report of each context.
10. These are results of smoke phase 1: the engines ran with different server shapes (see [settings audit](reports/settings.md)). Some results are suspect or failed. They are listed in [known issues](reports/known-issues.md). Nothing is hidden or removed.

## Separate measurement: DFlash2 drafting limits

[DFlash2 drafting limits on GB10](reports/dflash2-drafting.md): decode speed with different draft limits, on a newer build that has a DFlash2 drafter fix. It is not part of smoke phase 1 and its numbers are not comparable with the tables here.

## Glossary

- **Token**: a piece of text, about three quarters of a word. Engines count text in tokens.
- **tok/s**: tokens per second.
- **TTFT** (time to first token): the wait from sending a request to seeing the first token.
- **TPOT** and **decode speed**: TPOT is the time per output token after the first one. Decode speed is 1000 divided by TPOT in milliseconds. It is the speed one user sees while text streams in.
- **Prefill**: the engine reads the prompt before it can answer. Prefill speed is prompt tokens per second.
- **p99**: the value that 99 of 100 requests are below. It shows the slow cases.
- **Slot**: one place in the server for one request. Eight slots mean eight requests at the same time.
- **Context**: the most tokens one request may hold (prompt plus answer). We test 128k, 256k, 512k and 1M.
- **KV cache**: the memory where the model keeps what it has already read. It grows with every token.
- **Paged serving**: an engine feature that splits the KV cache into pages, so many requests can share a pool that is smaller than their total need. It can pause and resume requests.
- **MTP**: multi-token prediction, drafting with a head that is part of the model.
- **DFlash2**: drafting with a separate small model.
- **Drafting and acceptance**: the draft proposes tokens, the main model checks them. The acceptance rate is the share of proposed tokens that were kept.
- **Capacity-only**: a test where the engines do unequal work, for example when some requests fail. We show how many requests finished, and no speed.

## Headline charts (128k context, n=1)

Every chart has the direction on its axis and says if lower or higher is better. Suspect tests and the native-interface engine are not drawn.

![How fast one user gets text](charts/decode-128k.svg)

*How to read this: Each line is one engine and run. Higher means one user sees text arrive faster once it has started. More users share the machine, so the lines fall to the right.*

![Total text per second for all users](charts/throughput-128k.svg)

*How to read this: Each line is one engine and run. Higher means more text per second across all users together. The wait for the first word counts, so a slow start pulls the line down.*

![Wait for the first word](charts/ttft-128k.svg)

*How to read this: Each line is one engine and run. Lower means the first word appears sooner. Time to first token also holds the time spent reading the prompt.*

![Requests finished under heavy load](charts/capacity-128k.svg)

*How to read this: Each group of bars is one heavy-load test and each colour one engine. A full bar means every request finished. The engines do unequal work here, so this is a count of finished requests, not a speed comparison.*

![Memory in use at the peak](charts/memory-vs-context.svg)

*How to read this: Each line is one engine and run. The height is the most host memory in use at any moment. Lower leaves more room. Slot counts differ between points.*

Other contexts: [capacity-256k.svg](charts/capacity-256k.svg), [capacity-512k.svg](charts/capacity-512k.svg), [decode-256k.svg](charts/decode-256k.svg), [decode-512k.svg](charts/decode-512k.svg), [memory-vs-context.svg](charts/memory-vs-context.svg), [prefill-256k.svg](charts/prefill-256k.svg), [prefill-512k.svg](charts/prefill-512k.svg), [throughput-256k.svg](charts/throughput-256k.svg), [throughput-512k.svg](charts/throughput-512k.svg), [ttft-256k.svg](charts/ttft-256k.svg), [ttft-512k.svg](charts/ttft-512k.svg)

More charts: [charts/](charts/), one per measurement and context.

### Headline speed: decode-only next to end-to-end

Both speeds are labelled. Decode-only is the speed of one stream after the first token. End-to-end is output tokens over wall time and includes the wait for the first token, so it is lower. Neither is the speed on a prompt that drafting likes.

#### Context 128k

| engine, run | short-P1 decode-only (tok/s, higher is better) | short-P1 end-to-end (tok/s, higher is better; includes the wait for the first token) | long-4096 decode-only (tok/s, higher is better) | long-4096 end-to-end (tok/s, higher is better; includes the 4096-token prefill) |
|---|---:|---:|---:|---:|
| stock llama.cpp, no drafting | 58.7 | 42.7 | 57.7 | 42.4 |
| stock llama.cpp, MTP | 66.2 | 49.8 | 107.8 | 62.9 |
| stock llama.cpp, DFlash2 | 54.8 | 44.6 | 31.0 | 25.8 |
| LocalAI, no drafting | 61.5 | 56.2 | 58.3 | 42.5 |
| LocalAI, MTP | 62.9 | 57.0 | 88.8 | 55.4 |
| LocalAI, DFlash2 | 58.4 | 53.5 | 73.3 | 49.4 |
| Ollama, no drafting | 56.4† | 1.3† | no data | no data |
| Ollama, MTP | 67.1† | 1.8† | no data | no data |
| Strata (native), no drafting | 51.0 | 48.6 | 49.2 | 34.0 |
| Strata (native), MTP | 57.8 | 54.4 | 68.1 | 39.7 |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s |

Short cells use a list of random words, which is poor for drafting. Decode-only figures at 1 stream (128k, n=1): stock llama.cpp no drafting 59, MTP 66; LocalAI no drafting 62, MTP 63. On the 4K-prompt cell: stock MTP 108, LocalAI MTP 89, LocalAI DFlash2 73.

#### Context 256k

| engine, run | short-P1 decode-only (tok/s, higher is better) | short-P1 end-to-end (tok/s, higher is better; includes the wait for the first token) | long-4096 decode-only (tok/s, higher is better) | long-4096 end-to-end (tok/s, higher is better; includes the 4096-token prefill) |
|---|---:|---:|---:|---:|
| stock llama.cpp, no drafting | 57.1 | 39.5 | 57.4 | 42.1 |
| stock llama.cpp, MTP | 65.1 | 49.0 | 106.7 | 62.2 |
| stock llama.cpp, DFlash2 | 53.0 | 40.6 | 29.7 | 25.0 |
| LocalAI, no drafting | 60.6 | 55.7 | 57.7 | 42.2 |
| LocalAI, MTP | 60.2 | 54.9 | 90.0 | 55.9 |
| LocalAI, DFlash2 | 57.5 | 52.7 | 73.4 | 49.4 |
| Ollama, no drafting | 57.0† | 1.3† | no data | no data |
| Ollama, MTP | 64.4† | 1.8† | no data | no data |
| Strata (native), no drafting | 50.6 | 48.1 | 48.9 | 33.8 |
| Strata (native), MTP | 57.6 | 54.3 | 68.0 | 39.6 |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s |

Short cells use a list of random words, which is poor for drafting. Decode-only figures at 1 stream (128k, n=1): stock llama.cpp no drafting 59, MTP 66; LocalAI no drafting 62, MTP 63. On the 4K-prompt cell: stock MTP 108, LocalAI MTP 89, LocalAI DFlash2 73.

#### Context 512k

| engine, run | short-P1 decode-only (tok/s, higher is better) | short-P1 end-to-end (tok/s, higher is better; includes the wait for the first token) | long-4096 decode-only (tok/s, higher is better) | long-4096 end-to-end (tok/s, higher is better; includes the 4096-token prefill) |
|---|---:|---:|---:|---:|
| stock llama.cpp, no drafting | 57.3 | 39.8 | 57.1 | 42.0 |
| stock llama.cpp, MTP | 66.1 | 50.1 | 107.4 | 62.5 |
| stock llama.cpp, DFlash2 | 53.8 | 42.3 | 30.5 | 25.5 |
| LocalAI, no drafting | 60.6 | 55.8 | 58.0 | 42.4 |
| LocalAI, MTP | 64.9 | 58.9 | 89.7 | 55.6 |
| LocalAI, DFlash2 | 58.6 | 53.6 | 71.0 | 48.3 |
| Ollama, no drafting | pending | pending | pending | pending |
| Ollama, MTP | pending | pending | pending | pending |
| Strata (native), no drafting | pending | pending | pending | pending |
| Strata (native), MTP | pending | pending | pending | pending |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s |

Short cells use a list of random words, which is poor for drafting. Decode-only figures at 1 stream (128k, n=1): stock llama.cpp no drafting 59, MTP 66; LocalAI no drafting 62, MTP 63. On the 4K-prompt cell: stock MTP 108, LocalAI MTP 89, LocalAI DFlash2 73.



## High load and paged serving

These tests push a server past comfortable load: bursts on a server that is already busy, a memory pool smaller than the offered work, and long and short traffic mixed. This is where engines are expected to differ. Capacity-only tests show how many requests finished, and latency, never tok/s, because the engines do unequal work there. Only LocalAI with paging on ran in this phase, so there is no paging on/off comparison yet. Each value is one measurement (n=1).

### Context 128k

#### Capacity-only cells (counts and latency only, no tok/s)

The engines do unequal work here, so no speed is given. TTFT p99 and the number of gaps over 200 ms and 400 ms between streamed chunks are client-side values over the requests that completed.

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | 4k-pressure-P32 | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | failed | 9/9 | 9/9 | 32/32 | 64/64 | 0/32 | 0/16 |
| stock llama.cpp, DFlash2 | 0/32 | 9/9 | 9/9 | 32/32 | 64/64 | 0/32 | 0/16 |
| LocalAI, MTP | failed | 9/9 | 9/9 | 32/32 | 64/64 | 32/32‡ | 16/16‡ |
| LocalAI, DFlash2 | 32/32‡ | 9/9‡ | 9/9 | 32/32 | 64/64 | 32/32‡ | 16/16 |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | 4k-pressure-P32 | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | failed | 15019 | 3602 | 629 | 19106 | no data | no data |
| stock llama.cpp, DFlash2 | no data | 15317 | 4143 | 2599 | 83508 | no data | no data |
| LocalAI, MTP | failed | 834 | 5426 | 608 | 23480 | 505369‡ | 412083‡ |
| LocalAI, DFlash2 | 243105‡ | 920‡ | 5375 | 1015 | 17842 | 529109‡ | 398113 |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | 4k-pressure-P32 | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | failed | 136 | 41 | 119 | 1120 | no data | no data |
| stock llama.cpp, DFlash2 | no data | 236 | 141 | 1906 | 6338 | no data | no data |
| LocalAI, MTP | failed | 8 | 8 | 31 | 518 | 3269‡ | 1048‡ |
| LocalAI, DFlash2 | 3290‡ | 8‡ | 0 | 176 | 1390 | 7378‡ | 1328 |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | 4k-pressure-P32 | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | failed | 128 | 32 | 3 | 221 | no data | no data |
| stock llama.cpp, DFlash2 | no data | 136 | 32 | 1019 | 4212 | no data | no data |
| LocalAI, MTP | failed | 8 | 0 | 5 | 0 | 2389‡ | 1048‡ |
| LocalAI, DFlash2 | 2515‡ | 8‡ | 0 | 40 | 75 | 3283‡ | 1260 |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s | n/s |

![requests finished under heavy load](charts/capacity-128k.svg)

*How to read this: Each group of bars is one heavy-load test and each colour one engine. A full bar means every request finished. The engines do unequal work here, so this is a count of finished requests, not a speed comparison.*

#### Bursts on a busy server (half the slots already decoding)

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | 16/16 | 32/32 | 64/64‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 16/16‡ | 32/32‡ | 64/64‡ | 32/32‡ | 64/64‡ | 128/128‡ |
| LocalAI, MTP | 16/16 | 32/32 | 64/64‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 16/16 | 32/32‡ | 64/64‡ | 32/32 | 64/64‡ | 128/128‡ |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, median (TTFT p50, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | 4730 | 14825 | 38756‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 2157‡ | 3336‡ | 35827‡ | 9435‡ | 56893‡ | 175619‡ |
| LocalAI, MTP | 5282 | 14872 | 37198‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 1343 | 2099‡ | 20171‡ | 9316 | 25987‡ | 61562‡ |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | 13326 | 35800 | 75137‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 2164‡ | 29196‡ | 107921‡ | 61402‡ | 159708‡ | 368620‡ |
| LocalAI, MTP | 10767 | 30585 | 73778‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 1651 | 17778‡ | 38375‡ | 19225 | 52994‡ | 124952‡ |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | 123 | 346 | 815‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 1045‡ | 2213‡ | 4761‡ | 2514‡ | 4586‡ | 9413‡ |
| LocalAI, MTP | 11 | 25 | 60‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 17 | 68‡ | 130‡ | 45 | 103‡ | 216‡ |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | 31 | 73 | 259‡ | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 217‡ | 781‡ | 2697‡ | 1010‡ | 2574‡ | 6152‡ |
| LocalAI, MTP | 1 | 22 | 34‡ | n/s | n/s | n/s |
| LocalAI, DFlash2 | 7 | 27‡ | 89‡ | 27 | 86‡ | 108‡ |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

`failed` and `n/s` entries are cells that did not start or are not supported in that run; the reasons are at the end of this report. Gaps in a cell with unequal work are not comparable between engines.


Full tables and server settings: [reports/128k.md](reports/128k.md).

### Context 256k

#### Capacity-only cells (counts and latency only, no tok/s)

The engines do unequal work here, so no speed is given. TTFT p99 and the number of gaps over 200 ms and 400 ms between streamed chunks are client-side values over the requests that completed.

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 32/32 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 9/9 | 9/9 | 32/32 | 64/64 | 0/32 | 0/16 |
| LocalAI, MTP | n/s | n/s | 32/32 | n/s | failed | failed |
| LocalAI, DFlash2 | 9/9 | 9/9 | 32/32 | 64/64 | 16/32‡ | 16/16 |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 1718 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 15262 | 4161 | 25629 | 104358 | no data | no data |
| LocalAI, MTP | n/s | n/s | 9185 | n/s | failed | failed |
| LocalAI, DFlash2 | 810 | 5370 | 3498 | 28811 | 438188‡ | 824800 |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 116 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 232 | 73 | 1522 | 3951 | no data | no data |
| LocalAI, MTP | n/s | n/s | 24 | n/s | failed | failed |
| LocalAI, DFlash2 | 8 | 0 | 322 | 724 | 6142‡ | 2532 |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 7 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 136 | 32 | 877 | 2078 | no data | no data |
| LocalAI, MTP | n/s | n/s | 5 | n/s | failed | failed |
| LocalAI, DFlash2 | 8 | 0 | 94 | 76 | 3155‡ | 2438 |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

![requests finished under heavy load](charts/capacity-256k.svg)

*How to read this: Each group of bars is one heavy-load test and each colour one engine. A full bar means every request finished. The engines do unequal work here, so this is a count of finished requests, not a speed comparison.*

#### Bursts on a busy server (half the slots already decoding)

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 16/16‡ | 32/32‡ | 64/64‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 16/16‡ | 32/32 | 64/64‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, median (TTFT p50, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 6443‡ | 28595‡ | 74476‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 5306‡ | 15335 | 37766‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 25166‡ | 76174‡ | 155094‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 10833‡ | 31409 | 76673‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 338‡ | 1042‡ | 2256‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 12‡ | 47 | 144‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 202‡ | 598‡ | 1018‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 1‡ | 28 | 49‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

`failed` and `n/s` entries are cells that did not start or are not supported in that run; the reasons are at the end of this report. Gaps in a cell with unequal work are not comparable between engines.


Full tables and server settings: [reports/256k.md](reports/256k.md).

### Context 512k

#### Capacity-only cells (counts and latency only, no tok/s)

The engines do unequal work here, so no speed is given. TTFT p99 and the number of gaps over 200 ms and 400 ms between streamed chunks are client-side values over the requests that completed.

**Requests finished out of requests sent (higher is better)**

| engine, run (finished/sent; higher is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 32/32 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 9/9 | 9/9 | 32/32 | 64/64 | 0/32 | 0/16 |
| LocalAI, MTP | n/s | n/s | 32/32 | n/s | failed | failed |
| LocalAI, DFlash2 | 9/9 | 9/9 | 32/32 | 64/64 | 16/32 | 13/16‡ |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 1800 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 15223 | 4111 | 25482 | 104066 | no data | no data |
| LocalAI, MTP | n/s | n/s | 8821 | n/s | failed | failed |
| LocalAI, DFlash2 | 875 | 5413 | 693 | 27883 | 427834 | 753915‡ |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 130 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 227 | 155 | 1393 | 3614 | no data | no data |
| LocalAI, MTP | n/s | n/s | 26 | n/s | failed | failed |
| LocalAI, DFlash2 | 8 | 8 | 80 | 633 | 6959 | 2103‡ |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | mixed-32k | mixed-original | osteady8 | osteady16 | overload-100k | recovery-16k |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | 3 | n/s | failed | failed |
| stock llama.cpp, DFlash2 | 136 | 32 | 556 | 2350 | no data | no data |
| LocalAI, MTP | n/s | n/s | 5 | n/s | failed | failed |
| LocalAI, DFlash2 | 8 | 0 | 6 | 0 | 3391 | 2060‡ |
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
| LocalAI, DFlash2 | 16/16 | 32/32‡ | 64/64‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, median (TTFT p50, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 7813 | 28927‡ | 75395‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 5298 | 15482‡ | 37764‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)**

| engine, run (ms; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 29203 | 72199‡ | 151138‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 10980 | 32196‡ | 75402‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 200 ms between streamed chunks (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 347 | 889‡ | 2245‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 21 | 40‡ | 66‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

**Pauses over 400 ms (count, lower is better)**

| engine, run (count; lower is better) | busy-P16-N16 | busy-P16-N32 | busy-P16-N64 | busy-P32-N32 | busy-P32-N64 | busy-P32-N128 |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 238 | 466‡ | 1240‡ | n/s | n/s | n/s |
| LocalAI, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| LocalAI, DFlash2 | 2 | 24‡ | 40‡ | n/s | n/s | n/s |
| Ollama, MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), MTP | n/s | n/s | n/s | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

`failed` and `n/s` entries are cells that did not start or are not supported in that run; the reasons are at the end of this report. Gaps in a cell with unequal work are not comparable between engines.


Full tables and server settings: [reports/512k.md](reports/512k.md).



## For experts

### What was measured

- **Model:** Qwen4-35B-A3B, APEX I-Balanced v2 quantization (GGUF, 38,006,269,984 bytes). Strata ran its own native pack of the same model.
- **Machine:** one NVIDIA GB10 (DGX Spark class), 128 GB unified memory, Linux aarch64, CUDA 13.0. One job at a time owned the machine.
- **Runs:** no drafting; MTP; DFlash2 (not supported for Strata).
- **Contexts:** 128k, 256k and 512k tokens per request, then a 1M block (one slot, one very long prompt).
- **Fairness rules, engine settings per run, metric definitions and the list of cells:** [reports/method.md](reports/method.md).

### Engine versions and file hashes

| Item | Version | SHA-256 |
|---|---|---|
| Model GGUF (APEX I-Balanced v2, 38,006,269,984 bytes) | Qwen4-35B-A3B | `09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0` |
| DFlash2 drafter GGUF (BF16, 801,484,128 bytes) | | `33a8191b14f7c9160c94246b6c59203a2974bfc91dd64c3eb282af656e614603` |
| stock llama-server | llama.cpp commit 882eca0e008e73a3f475e86416c10d59c6c0ca90, unpatched; CUDA 13.0, arch 121a | `610740822c9aa10df9b3a8e1cab06d199217d82b3001de4f16ed65d8ba1a5e2d` |
| LocalAI frontend `local-ai` | master 2f622ad606f7e1ca49be02b6cd4d99d43051ea48, Go 1.26.0, tags `nosqlite,purego_utp` | `dc36e1359f434952781e1686c8a168eaa5be4b7f58d3e308e3f48330068bd902` |
| LocalAI llama.cpp backend `grpc-server` | same llama.cpp pin plus a 43-patch series, CUDA 13.0, arch 121a | `d9032e9a8662806cbe3ff55ccadd4d2002f92751e1641db2cb9d1c5e7efd44ae` |
| Ollama | 0.40.21 (release tarball sha256 `3c1ea88ea926ff2996ded5d2062a4fca3cccde198b2b3997603b10d121a8be67`) | `2d40f7c94b5c2ece516323d281e1e33374017306260a3610b9a735a927a8376a` |
| Strata `strata-q4-lite` | 0.1.77 | `1fda839f585030ef830d86724f16b7345aeb55144396feb1db9f827205be18f0` |
| Strata native pack (Balanced) (22,636,199,936 bytes) | | `8f2ee55fe78b42653909e2d21caa8a120e7e9cf055b4af30506b2beca1340be7` |
| Strata PLE GGUF (Q8_0) (21,760,423,792 bytes) | | `d40e5a44c5859d1a9c215c219feb1108d212898f8f3b74565703e3147d7bbf56` |
| Strata MTP pack (375,226,368 bytes) | | `a88c15d27b271bb379ff03755c49bea761d5c17ec55ddb0b3ef36e1a3eebcbc2` |

All other hashes, sizes and version output of each job: [data/preflight.json](data/preflight.json). Every job checked them before it started.

### Historical coverage

Cell rows per context, engine and run. `pending` marks a missing row in this snapshot. Job list with exit codes and peak memory: [data/jobs.csv](data/jobs.csv). Servers that were started: [data/servers.csv](data/servers.csv).

| context | engine, run | ok | not supported | failed to start | pending |
|---|---|---:|---:|---:|---:|
| 128k | stock llama.cpp, no drafting | 6 | 0 | 0 | 0 |
| 128k | stock llama.cpp, MTP | 27 | 8 | 1 | 0 |
| 128k | stock llama.cpp, DFlash2 | 36 | 0 | 0 | 0 |
| 128k | LocalAI, no drafting | 6 | 0 | 0 | 0 |
| 128k | LocalAI, MTP | 27 | 8 | 1 | 0 |
| 128k | LocalAI, DFlash2 | 36 | 0 | 0 | 0 |
| 128k | Ollama, no drafting | 5 | 1 | 0 | 0 |
| 128k | Ollama, MTP | 8 | 28 | 0 | 0 |
| 128k | Strata (native), no drafting | 5 | 1 | 0 | 0 |
| 128k | Strata (native), MTP | 7 | 27 | 0 | 0 |
| 128k | Strata (native), DFlash2 | 0 | 36 | 0 | 0 |
| 256k | stock llama.cpp, no drafting | 6 | 0 | 0 | 0 |
| 256k | stock llama.cpp, MTP | 10 | 23 | 2 | 0 |
| 256k | stock llama.cpp, DFlash2 | 27 | 8 | 0 | 0 |
| 256k | LocalAI, no drafting | 6 | 0 | 0 | 0 |
| 256k | LocalAI, MTP | 10 | 23 | 2 | 0 |
| 256k | LocalAI, DFlash2 | 27 | 8 | 0 | 0 |
| 256k | Ollama, no drafting | 5 | 1 | 0 | 0 |
| 256k | Ollama, MTP | 8 | 27 | 0 | 0 |
| 256k | Strata (native), no drafting | 5 | 1 | 0 | 0 |
| 256k | Strata (native), MTP | 7 | 27 | 0 | 0 |
| 256k | Strata (native), DFlash2 | 0 | 35 | 0 | 0 |
| 512k | stock llama.cpp, no drafting | 6 | 0 | 0 | 0 |
| 512k | stock llama.cpp, MTP | 10 | 23 | 2 | 0 |
| 512k | stock llama.cpp, DFlash2 | 27 | 8 | 0 | 0 |
| 512k | LocalAI, no drafting | 6 | 0 | 0 | 0 |
| 512k | LocalAI, MTP | 10 | 23 | 2 | 0 |
| 512k | LocalAI, DFlash2 | 27 | 8 | 0 | 0 |
| 512k | Ollama, no drafting | 0 | 2 | 0 | 4 |
| 512k | Ollama, MTP | 0 | 28 | 0 | 7 |
| 512k | Strata (native), no drafting | 0 | 2 | 0 | 4 |
| 512k | Strata (native), MTP | 0 | 28 | 0 | 7 |
| 512k | Strata (native), DFlash2 | 0 | 35 | 0 | 0 |
| 1m | stock llama.cpp, MTP | 0 | 0 | 0 | 3 |
| 1m | stock llama.cpp, DFlash2 | 0 | 0 | 0 | 3 |
| 1m | LocalAI, MTP | 0 | 0 | 0 | 3 |
| 1m | LocalAI, DFlash2 | 0 | 0 | 0 | 3 |
| 1m | Ollama, MTP | 0 | 0 | 0 | 3 |
| 1m | Strata (native), MTP | 0 | 0 | 0 | 3 |


### Reports and data

- Reports: [128k](reports/128k.md) | [256k](reports/256k.md) | [512k](reports/512k.md) | [1M](reports/1m.md) | [method](reports/method.md) | [settings audit](reports/settings.md) | [known issues](reports/known-issues.md)
- [data/](data/): `summary_cells.csv` (one row per cell, engine and run, with min, median and max), `summary_reps.csv` (one row per planned row), `exactness.csv` (text identity of drafting runs), `suspects.csv`, `plan.json`, `jobs.csv`, `servers.csv`, `preflight.json`.
- [charts/](charts/): SVG charts. [harness/](harness/): the code that produced the data.

### How to re-run

```
python3 harness/make_plan.py --out plan.json
bash harness/run_job.sh ...        # see harness/README.md: one engine, one run, one context per job
python3 harness/aggregate.py --plan data/plan.json --results RESULTS_DIR --out data
python3 harness/build_report.py --data data --root . --status-file STATUS.json
python3 harness/charts.py --data data --out charts
```

The historical base traces are absent (see [method](reports/method.md#what-is-not-published-here)).
