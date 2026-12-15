# Qwen4-35B-A3B serving measurements

[**RTX 5090**](#rtx-5090) · [**GB10**](#gb10) · [**Thor**](#thor) · [**Drafting across engines**](drafting.md) · [**RTX 5090 drafting**](#rtx-5090-single-stream-decode-with-and-without-drafting) · [**GB10 drafting**](#gb10-single-stream-decode-with-and-without-drafting) · [**35-cell paged serving**](paged.md) · [**Where Basalt gained time**](basalt.md) · [**CUDA patch decisions**](#cuda-patch-decisions) · [Comparison limits](#limits-on-comparisons) · [Technical appendix](#technical-appendix)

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

APEX means I-Balanced v2 GGUF. Strata uses its Balanced pack with a Q8_0 embedding table. Basalt uses NVFP4. The Strata and Basalt serving commands used here require native model packs and cannot load the full Q8_0 GGUF. [Routed expert precision and embedding formats](quantization.md)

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

[Draft counts, text matches, long prompts and exclusions](drafting.md#rtx-5090)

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

[Server settings and output checks](../harness/draft/README.md) · [Measurements](../data/draft/summary.csv)

### RTX 5090 APEX and native packs

Stock llama.cpp and LocalAI keep the per-layer embedding table (PLE) in host RAM and all experts on the GPU.
Ollama reads the PLE on demand. Strata reads it from disk. Basalt requests RAM. PolyStrata maps the file and its 512-token prefill varied across runs.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#rtx5090-apex-i-balanced-v2-ple-ram-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>225.50</b><br>5,757.60<br>107.48 | <b>217.69</b><br>12,236.66<br>376.34 | <b>212.77</b><br>13,658.94<br>1,321.84 | 405.03 | 496.43 |
| [LocalAI](#rtx5090-apex-i-balanced-v2-ple-ram-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>244.71</b><br>7,143.85<br>91.43 | <b>237.29</b><br>12,401.97<br>370.79 | <b>231.12</b><br>13,690.87<br>1,326.78 | 463.22 | 598.43 |
| [Ollama](#rtx5090-apex-i-balanced-v2-off-generate) | APEX<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>171.70</b><br>842.07<br>709.60 | <b>160.47</b><br>1,148.43<br>3,849.70 | <b>174.23</b><br>1,708.94<br>9,601.49 | 230.14 | 194.30 |
| [Strata](#rtx5090-balanced-ple-q8-0-off-native) | Balanced<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>161.98</b><br>743.54<br>689.44 | <b>159.79</b><br>941.05<br>4,355.93 | <b>154.54</b><br>2,048.15<br>8,008.08 | 221.22 | 238.29 |
| [PolyStrata](#rtx5090-apex-i-balanced-v2-off-native) | APEX<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>208.69</b><br>2,480.62<br>214.28 | <b>243.50</b><br>13,057.06<br>320.15 | <b>234.17</b><br>12,390.53<br>1,328.33 | 377.23 | 607.16 |
| [Basalt](#rtx5090-nvfp4-off-native) | NVFP4 pack<br>native | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>332.38</b><br>8,037.68<br>68.32 | excluded | <b>319.61</b><br>39,651.50<br>420.42 | 606.20 | 819.71 |

[RTX 5090 APEX and native packs · 512-token chart](../charts/extended/rtx5090-apex-i-balanced-v2-overview.svg) · [Patched standalone llama.cpp and other placements](#rtx-5090-memory-placement-with-apex-i-balanced-v2)

<a name="rtx5090-q8-0-experts-ram-completions"></a>

### RTX 5090 Q8_0

Stock llama.cpp and LocalAI run nine expert layers on the CPU and read the PLE on demand.
CPU contention differed across runs. Ollama read from storage. PolyStrata cached some experts on the GPU.
See the [placement tests](#rtx-5090-memory-placement-with-q8_0) before comparing speeds.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#rtx5090-q8-0-experts-ram-completions-details) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>20.92</b><br>771.85<br>680.44 | <b>26.63</b><br>1,132.41<br>3,653.82 | <b>30.44</b><br>2,076.13<br>8,008.33 | 50.34 | 82.28 |
| [LocalAI](#rtx5090-q8-0-experts-ram-completions-details) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>76.98</b><br>812.23<br>649.15 | <b>77.30</b><br>1,115.61<br>3,712.03 | <b>73.73</b><br>2,060.00<br>8,072.15 | — | — |
| [Ollama](#rtx5090-q8-0-off-generate) | Q8_0<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>21.48</b><br>464.34<br>1,139.07 | <b>24.47</b><br>819.97<br>5,060.89 | <b>23.66</b><br>1,120.75<br>14,642.45 | 42.58 | 60.28 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](#rtx5090-q8-0-off-native) | Q8_0<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>115.92</b><br>752.72<br>683.81 | <b>147.59</b><br>902.18<br>4,548.33 | <b>119.19</b><br>2,139.94<br>7,733.41 | 206.86 | excluded |
| Basalt | — | — | — | — | — | — | — | — | — |

[RTX 5090 Q8_0 · 512-token chart](../charts/extended/rtx5090-q8-0-overview.svg) · [Patched standalone llama.cpp and other placements](#rtx-5090-memory-placement-with-q8_0)

### RTX 5090 NVFP4-GGUF

This GGUF mixes NVFP4 gate and up tensors with Q5_K down tensors and an IQ4_NL embedding table.
Where available, the Basalt row repeats the separate native pack from the first table.

[Why Basalt and LocalAI differ on long prompts and at eight streams](../reports/basalt.md)

Stock llama.cpp and LocalAI keep the embedding table in host memory. Ollama reads it on demand.
PolyStrata prefill ranged from 2,144 to 7,805 tokens/s at 512 tokens with one stream.
Stock and patched llama.cpp both selected FP4 matrix multiplication during prefill. After the first token, the single-stream traces showed matrix-vector kernels with Q8_1 activations.
See the [model layout and launch commands](../harness/extended/rtx5090/nvfp4/README.md).

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#rtx5090-nvfp4-gguf-ple-ram-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>199.98</b><br>7,752.88<br>83.73 | <b>195.24</b><br>14,062.22<br>327.78 | <b>189.88</b><br>15,430.90<br>1,170.16 | 406.39 | 501.95 |
| [LocalAI](#rtx5090-nvfp4-gguf-ple-ram-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>217.76</b><br>7,946.61<br>82.14 | <b>209.26</b><br>14,180.37<br>326.41 | <b>207.78</b><br>15,561.72<br>1,160.28 | 436.66 | 591.16 |
| [Ollama](#rtx5090-nvfp4-gguf-off-generate) | NVFP4-GGUF<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>164.70</b><br>1,406.39<br>370.48 | <b>157.45</b><br>1,867.16<br>2,206.26 | <b>155.25</b><br>2,291.43<br>7,183.51 | 185.53 | 383.13 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](#rtx5090-nvfp4-gguf-off-native) | NVFP4-GGUF<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>232.69</b><br>7,664.67<br>69.93 | <b>228.23</b><br>14,654.74<br>282.67 | <b>227.68</b><br>14,631.18<br>1,121.36 | 407.74 | 606.13 |
| [Basalt](#rtx5090-nvfp4-off-native) | NVFP4 pack<br>native | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>332.38</b><br>8,037.68<br>68.32 | excluded | <b>319.61</b><br>39,651.50<br>420.42 | 606.20 | 819.71 |

[RTX 5090 NVFP4-GGUF · 512-token chart](../charts/extended/rtx5090-nvfp4-gguf-overview.svg)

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

[Draft counts, text matches, long prompts and exclusions](drafting.md#gb10)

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

[Prompts, draft limits and ranges](../reports/dflash2-drafting.md) · [Individual runs](../data/dflash2-drafting/runs.csv)

The separate paged tests cover [no drafting](paged.md#gb10-without-drafting) and [MTP](paged.md#gb10-with-built-in-multi-token-prediction) with one run per case.

### GB10 APEX and native packs

PolyStrata expanded its expert cache from 75 to 5,497 entries during the one-stream series.
The prompt lengths therefore reflect different cache conditions. Both concurrent runs held all 10,240 experts.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#gb10-apex-i-balanced-v2-off-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>57.85</b><br>1,643.55<br>314.19 | <b>56.62</b><br>2,303.66<br>1,785.05 | <b>55.86</b><br>2,307.92<br>7,162.06 | 111.99 | 143.46 |
| [LocalAI](#gb10-apex-i-balanced-v2-off-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>62.22</b><br>1,653.69<br>315.51 | <b>61.17</b><br>2,311.83<br>1,781.18 | <b>59.76</b><br>2,304.31<br>7,169.76 | 108.87 | 139.27 |
| [Ollama](#gb10-apex-i-balanced-v2-off-generate) | APEX<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>48.29</b><br>1,610.34<br>324.91 | excluded | <b>54.98</b><br>2,257.14<br>7,297.36 | 111.35 | 136.49 |
| [Strata](#gb10-balanced-ple-q8-0-off-native) | Balanced<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>53.80</b><br>1,514.34<br>340.21 | <b>52.99</b><br>1,623.79<br>2,527.17 | <b>52.47</b><br>1,597.66<br>10,268.16 | 87.81 | 81.95 |
| [PolyStrata](#gb10-apex-i-balanced-v2-off-native) | APEX<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>35.51</b><br>1,111.59<br>502.01 | <b>40.41</b><br>1,737.43<br>2,513.91 | <b>45.81</b><br>1,731.63<br>10,387.93 | 101.37 | 139.58 |
| [Basalt](#gb10-nvfp4-off-native) | NVFP4 pack<br>native | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>57.94</b><br>2,281.64<br>246.38 | excluded | <b>56.60</b><br>7,272.40<br>2,305.09 | 112.02 | 153.50 |

[GB10 APEX and native packs · 512-token chart](../charts/extended/gb10-apex-i-balanced-v2-overview.svg)

### GB10 Q8_0

PolyStrata expanded its expert cache from 3,143 to 5,765 entries during the one-stream series.
All three prompt lengths include this startup period. The P4 and P8 servers held all 10,240 experts.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#gb10-q8-0-off-completions) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>51.58</b><br>1,468.22<br>351.07 | <b>51.25</b><br>2,248.97<br>1,826.64 | <b>50.11</b><br>2,255.33<br>7,326.35 | 94.86 | 124.06 |
| [LocalAI](#gb10-q8-0-off-completions) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>54.16</b><br>1,475.38<br>353.99 | <b>53.43</b><br>2,277.68<br>1,807.47 | <b>52.43</b><br>2,259.50<br>7,320.32 | 92.59 | 121.50 |
| [Ollama](#gb10-q8-0-off-generate) | Q8_0<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>51.21</b><br>1,447.17<br>361.01 | <b>50.73</b><br>2,198.81<br>1,875.52 | <b>49.82</b><br>2,211.04<br>7,446.30 | 93.44 | 121.36 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](#gb10-q8-0-off-native) | Q8_0<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>41.94</b><br>1,133.50<br>468.09 | <b>43.24</b><br>1,609.11<br>2,668.49 | <b>43.21</b><br>1,441.80<br>12,395.91 | 92.51 | 119.70 |
| Basalt | — | — | — | — | — | — | — | — | — |

[GB10 Q8_0 · 512-token chart](../charts/extended/gb10-q8-0-overview.svg)

### GB10 NVFP4-GGUF

This GGUF mixes NVFP4 gate and up tensors with Q5_K down tensors and an IQ4_NL embedding table.
Where available, the Basalt row repeats the separate native pack from the first table.

[How the Basalt comparison changes on GB10](basalt.md#how-much-changes-on-gb10)

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#gb10-nvfp4-gguf-off-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>57.30</b><br>1,932.33<br>267.74 | <b>55.89</b><br>2,597.62<br>1,582.48 | <b>54.92</b><br>2,599.26<br>6,361.55 | 110.80 | 143.66 |
| [LocalAI](#gb10-nvfp4-gguf-off-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>59.06</b><br>1,922.93<br>270.88 | <b>58.10</b><br>2,597.53<br>1,586.09 | <b>56.60</b><br>2,574.34<br>6,429.68 | 110.55 | 145.03 |
| [Ollama](#gb10-nvfp4-gguf-off-generate) | NVFP4-GGUF<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>55.08</b><br>1,878.66<br>279.83 | <b>53.88</b><br>2,550.54<br>1,620.72 | <b>52.97</b><br>2,547.84<br>6,472.67 | 116.53 | 147.18 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](#gb10-nvfp4-gguf-off-native) | NVFP4-GGUF<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>66.41</b><br>2,178.72<br>258.26 | <b>65.18</b><br>2,892.86<br>1,435.97 | <b>64.74</b><br>2,877.87<br>5,713.40 | 119.99 | 154.63 |
| [Basalt](#gb10-nvfp4-off-native) | NVFP4 pack<br>native | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>57.94</b><br>2,281.64<br>246.38 | excluded | <b>56.60</b><br>7,272.40<br>2,305.09 | 112.02 | 153.50 |

[GB10 NVFP4-GGUF · 512-token chart](../charts/extended/gb10-nvfp4-gguf-overview.svg)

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

[Draft counts, text matches, long prompts and exclusions](drafting.md#thor)

Strata reads its embedding table from disk. The Basalt release does not support Thor.

LocalAI and stock llama.cpp often returned different text even with one stream.
Check the [response hashes](#limits-on-comparisons) before interpreting speed differences.

### Thor APEX and native packs

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#thor-apex-i-balanced-v2-off-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>49.30</b><br>906.48<br>567.43 | <b>48.59</b><br>1,168.96<br>3,510.69 | <b>47.03</b><br>1,136.27<br>14,458.31 | 82.31 | 96.35 |
| [LocalAI](#thor-apex-i-balanced-v2-off-completions) | APEX<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>51.99</b><br>906.79<br>568.45 | <b>51.14</b><br>1,176.03<br>3,492.28 | <b>49.12</b><br>1,135.91<br>14,471.37 | 80.02 | 95.19 |
| [Ollama](#thor-apex-i-balanced-v2-off-generate) | APEX<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>49.47</b><br>902.66<br>573.73 | excluded | <b>46.62</b><br>1,205.03<br>13,641.36 | 85.03 | 101.95 |
| [Strata](#thor-balanced-ple-q8-0-off-native) | Balanced<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>42.27</b><br>828.61<br>619.34 | <b>41.62</b><br>905.17<br>4,529.43 | <b>41.68</b><br>895.67<br>18,306.86 | 54.89 | 57.39 |
| [PolyStrata](#thor-apex-i-balanced-v2-off-native) | APEX<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>53.28</b><br>1,033.72<br>522.57 | <b>52.45</b><br>1,237.39<br>3,335.05 | <b>52.64</b><br>1,213.08<br>13,529.12 | 84.19 | 104.12 |
| Basalt | — | — | — | — | — | — | — | — | — |

[Thor APEX and native packs · 512-token chart](../charts/extended/thor-apex-i-balanced-v2-overview.svg)

### Thor Q8_0

PolyStrata filled its expert cache during the 512-token test. TTFT includes that work.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#thor-q8-0-off-completions) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>42.99</b><br>935.69<br>548.91 | <b>42.62</b><br>1,261.33<br>3,253.33 | <b>40.93</b><br>1,223.04<br>13,441.61 | 73.14 | 92.36 |
| [LocalAI](#thor-q8-0-off-completions) | Q8_0<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>44.79</b><br>942.28<br>547.87 | <b>44.21</b><br>1,266.36<br>3,244.19 | <b>42.83</b><br>1,224.34<br>13,431.25 | 75.00 | 93.20 |
| [Ollama](#thor-q8-0-off-generate) | Q8_0<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>42.58</b><br>932.06<br>555.49 | <b>42.41</b><br>1,331.49<br>3,088.18 | <b>41.11</b><br>1,301.64<br>12,630.66 | 76.02 | 94.63 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](#thor-q8-0-off-native) | Q8_0<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>45.65</b><br>311.64<br>16,663.21 | <b>47.67</b><br>1,444.08<br>2,860.93 | <b>47.72</b><br>1,457.82<br>11,286.79 | 85.27 | 109.27 |
| Basalt | — | — | — | — | — | — | — | — | — |

[Thor Q8_0 · 512-token chart](../charts/extended/thor-q8-0-overview.svg)

### Thor NVFP4-GGUF

This GGUF mixes NVFP4 gate and up tensors with Q5_K down tensors and an IQ4_NL embedding table.
Where available, the Basalt row repeats the separate native pack from the first table.

| Engine | Model and API | Draft | Context<br>tokens | One stream | 512 in | 4,096 in | 16,384 in | 4 streams<br>tok/s | 8 streams<br>tok/s |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [Stock llama.cpp](#thor-nvfp4-gguf-off-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>39.32</b><br>894.96<br>574.47 | <b>38.70</b><br>1,174.89<br>3,493.35 | <b>37.60</b><br>1,141.03<br>14,450.59 | 76.03 | 94.76 |
| [LocalAI](#thor-nvfp4-gguf-off-completions) | NVFP4-GGUF<br>completions | Off | 32,768<br>shared | <b>Decode</b><br>Prefill<br>TTFT | <b>42.09</b><br>937.68<br>550.37 | <b>41.83</b><br>1,175.59<br>3,491.42 | <b>40.37</b><br>1,143.56<br>14,374.52 | 74.86 | 94.29 |
| [Ollama](#thor-nvfp4-gguf-off-generate) | NVFP4-GGUF<br>generate | Off | 32,768<br>per slot | <b>Decode</b><br>Prefill<br>TTFT | <b>39.19</b><br>921.29<br>562.20 | <b>38.57</b><br>1,233.75<br>3,335.13 | <b>37.40</b><br>1,195.12<br>13,754.41 | 81.44 | 99.61 |
| Strata | — | — | — | — | — | — | — | — | — |
| [PolyStrata](#thor-nvfp4-gguf-off-native) | NVFP4-GGUF<br>native | Off | 32,768<br>max | <b>Decode</b><br>Prefill<br>TTFT | <b>57.75</b><br>706.89<br>750.23 | <b>56.40</b><br>1,008.22<br>4,087.82 | <b>56.09</b><br>982.48<br>16,699.35 | 74.28 | 85.12 |
| Basalt | — | — | — | — | — | — | — | — | — |

[Thor NVFP4-GGUF · 512-token chart](../charts/extended/thor-nvfp4-gguf-overview.svg)

## CUDA patch decisions

**Keep the existing defaults for this APEX model on the RTX 5090.**
These tests use the patched standalone server. The one-stream tests repeat three prompts twice at each length.
Controls A, B and C run with the default settings. A download overlapped the early runs.
Control A used up to 825 MiB of swap. Small differences from this control need a clean repeat.

| Patch | Observation | Decision for this workload |
|---|---|---|
| 0010 · Tile order | Only 2 of 18 response hashes matched both controls. Two runs of the same 4,096-token prompt repeated a numeric pattern in a filename. | Leave the override off. Investigate the changed outputs before comparing speed. |
| 0012 · Padding | The grouped-query ratio is eight. It already fills the tile. | No padding to remove here. |
| 0014 · Weight staging | Disabling staging reduced median decode speed at all three lengths against controls B and C. At 512 tokens, decode fell to 231.73 tokens/s from 243.79 and 241.24. | Keep staging enabled. |
| 0015 · Matrix-matrix threshold | The SM 120 path uses the upstream threshold. | No change for this GPU. |
| 0016 · Group by expert | Grouping reduced total throughput to 397.21 tokens/s at P4 and 493.12 at P8. Both controls exceeded 443 at P4 and 587 at P8. | Leave the override off. |
| 0025 · Inclusive gate threshold | Both trials decoded more slowly than control B at all three lengths. The threshold made 165 of 330 traced gate launches eligible for 0024. | Leave the override off. |
| 0024 · Split gate | With 0025 enabled, split improved decode against both inclusive trials at all three lengths. It still trailed control B at every length. | Keep the default gate path. |
| 0026 · Matrix-vector geometry | At 512 tokens, forcing the layout reduced single-stream decode to 229.08 tokens/s from 239.81 and 242.74. It trailed both controls at 4K and 16K too. | Leave the override off. All 18 output hashes changed. |
| 0096 · Lightning indexer | With four streams, the repeat measured 146.45 tokens/s per stream with the override off and 145.26 with it on. The isolated kernel result did not carry over. | Leave the override off. |
| 0097 · Fused normalization | Across [three pairs](../data/extended/rtx5090/hc-pairs.csv) without observed swap, prefill changed by +1.87%, +1.48% and −0.67% at 4,096 tokens. At 16,384 it fell by 0.32% to 0.33% each time. | Leave the override off. |

The [dispatch traces](../data/extended/rtx5090/launch-counts.csv) include graph capture and exclude graph replay.
On Q8_0, all 84 traced fused gates kept the long-row path. The short-row split in 0024 did not activate.
On APEX, the 0014 diagnostic changed all 3,229 observed matrix-vector launches from staged to unstaged.
In the [0097 repeats](../harness/extended/rtx5090/README.md#patch-0097-repeats-on-apex), the first control used up to 1,280 MiB of swap during measurement.
We kept pair 1 as a diagnostic. In pairs 2 to 4, all 18 response hashes matched and the server recorded no storage reads during measured requests.
The 0097 diagnostic recorded 316 normalization quantization launches and 316 matching pre-kernel launches.
Use the [measured comparisons](../data/extended/rtx5090/switch-comparison.csv),
[ranges](../data/extended/rtx5090/switch-summary.csv), [four-stream repeats](../harness/extended/rtx5090/README.md#repeats)
and [reproduction commands](../harness/extended/rtx5090/README.md#cuda-switches-on-apex) to check the timing results.
Output differences alone cannot establish a kernel error.

## RTX 5090 memory placement with APEX-I-Balanced-v2

On this 32 GiB GPU, the APEX model fits with all experts on the GPU if the per-layer embedding table (PLE) stays in host RAM.
That configuration decoded **243.54 tokens/s** in the patched standalone server.
Moving four expert layers to the CPU reduced the median to **128.23 tokens/s**.
For this model and memory budget, try moving the PLE table first.

One stream, 512 prompt tokens, 128 generated tokens. All rates are medians.
Prefill measures prompt processing. TTFT measures the wait for the first output token.

| Engine | Placement | Prefill tok/s | TTFT ms | Decode tok/s |
|---|---|---:|---:|---:|
| LocalAI | PLE in RAM, all experts on GPU | 7,143.85 | 91.43 | 244.71 |
| Patched llama.cpp | PLE in RAM, all experts on GPU | 6,494.08 | 97.97 | 243.54 |
| llama.cpp | PLE in RAM, all experts on GPU | 5,757.60 | 107.48 | 225.50 |
| Patched llama.cpp | PLE and four expert layers on CPU | 3,588.98 | 162.86 | 128.23 |
| llama.cpp | PLE and four expert layers on CPU | 3,517.33 | 165.89 | 129.53 |
| Patched llama.cpp | 20 GiB GPU and 3 GiB host cache | 444.37 | 1,172.43 | 139.70 |
| Patched llama.cpp | 16 GiB GPU and 4 GiB host cache | 196.59 | 2,683.42 | 79.26 |

LocalAI includes its HTTP and gRPC services. Patched llama.cpp runs the server directly.
The streaming runs read data from storage. The 16 GiB GPU cache run also used swap.
The [direct I/O counters](../data/extended/rtx5090/stream.csv) cover the entire server lifetime, including warmup.
Large batches read 25.76 GiB and 22.03 GiB respectively for the 16 GiB and 20 GiB GPU caches.
See the [build and run commands](../harness/extended/rtx5090/README.md) and [memory measurements](../data/extended/rtx5090/memory.csv).

## RTX 5090 memory placement with Q8_0

**The initial Q8_0 runs cannot isolate the effect of the LocalAI API.**
The VM lost 1.355% to 3.541% of CPU time to other workloads during the stock runs and at most 0.023% during the API runs.
The first patched run lacks CPU contention samples for the 512-token prompt.
A [separate repeat](../data/extended/rtx5090/q8/diagnostics-summary.csv) at 512 tokens changed stock decode from 20.92 to 34.57 tokens/s.
Patched decode changed from 20.83 to 17.03 tokens/s. This placement was sensitive to run conditions.
The standalone servers disabled weight repacking. The gRPC service used its default.
The [repack diagnostic](../harness/extended/rtx5090/README.md#q8_0-controls) could not confirm a repack kernel on this x86 host.
See the [CPU scheduling notes](../harness/extended/rtx5090/README.md#cpu-scheduling-and-comparisons) and [samples](../data/extended/rtx5090/q8/steal.csv).

One stream, 512 prompt tokens, 128 generated tokens. All rates are medians.
Prefill measures prompt processing. TTFT measures the wait for the first output token.

| Engine | Placement | Prefill tok/s | TTFT ms | Decode tok/s |
|---|---|---:|---:|---:|
| Patched llama.cpp | Seven expert layers on CPU, lazy PLE reads | 680.12 | 769.55 | 43.13 |
| LocalAI | Nine expert layers on CPU, lazy PLE reads | 812.23 | 649.15 | 76.98 |
| Patched llama.cpp | Nine expert layers on CPU, lazy PLE reads | 679.85 | 769.72 | 20.83 |
| llama.cpp | Nine expert layers on CPU, lazy PLE reads | 771.85 | 680.44 | 20.92 |
| Patched llama.cpp | 24 GiB GPU and 8 GiB host cache | 114.70 | 4,480.94 | 53.40 |

LocalAI includes its HTTP and gRPC services. Patched llama.cpp runs the server directly.
Moving two expert layers back to the GPU changed all three measured output hashes at 512 tokens.
The 24 GiB GPU cache run used [direct I/O](../data/extended/rtx5090/q8/stream.csv).
The three measured bursts read 5,553, 5,182 and 3,890 MiB from storage.
See the [build and run commands](../harness/extended/rtx5090/README.md) and [memory measurements](../data/extended/rtx5090/q8/memory.csv).

## Technical appendix

[Method](#method) · [Limits on comparisons](#limits-on-comparisons) · [All configurations](#coverage)

## Method

Each request asks for 128 output tokens. P is the number of simultaneous requests.
The appendix tables separate devices, weights, modes, and interfaces. Compare rows only within a group at the same prompt length and P.
Engine settings and memory placement can still differ within a group.

Each cell shows the median across at least three measured bursts. The charts show the full range.
For P above one, the client first takes the median across requests in each burst.
Total throughput divides all output tokens by burst time, including prefill.
The engine reports prefill time. TTFT measures the wait for the first output. TPOT measures the interval between subsequent tokens.
Lower TTFT and TPOT are better. Higher token rates are better.

In the appendix, a dash marks an unavailable metric or a cell with incomplete or unequal work.
The completed count includes short responses. The valid count requires every request in a burst to pass the work checks.

[Method and replay instructions](../harness/extended/README.md) · [Medians and ranges](../data/extended/summary.csv) · [Request records](../data/extended/)

## Limits on comparisons

**Repetitive outputs.** These responses count as completed. The speed tables omit the entire affected scenario.
The [output checks](../harness/extended/README.md#output-screening) detect some loops. They cannot establish accuracy.
Request indices start at zero.

| Device | Engine | Weights | Mode | Prompt | P | Burst | Request | Observation |
|---|---|---|---|---:|---:|---:|---:|---|
| GB10 | Ollama | APEX-I-Balanced-v2 | off | 4,096 | 1 | 2 | 0 | Repeated numeric pattern in a filename |
| RTX 5090 | Basalt | NVFP4 | off | 4,096 | 1 | 2 | 0 | 115 consecutive zero digits, also seen in a [fresh process](../data/extended/native/rtx5090-basalt-repeat.jsonl) |
| RTX 5090 | PolyStrata | Q8_0 | off | 512 | 8 | 3 | 5 | A 16-token pattern repeats across 48 tokens |
| GB10 | Basalt | NVFP4 | off | 4,096 | 1 | 2 | 0 | 115 consecutive zero digits |
| AMD Strix Halo (Radeon 8060S) | Patched llama.cpp | APEX-I-Balanced-v2 | off | 512 | 8 | 3 | 5 | text fragment repeated at least eight times |
| Thor | Ollama | APEX-I-Balanced-v2 | off | 4,096 | 1 | 2 | 0 | Repeated numeric pattern in a filename |

**Output text can differ even with one stream.** Each entry counts identical SHA-256 hashes of the response text from stock llama.cpp and the LocalAI HTTP API.
We pair the same prompts by burst and request index. A dash means the two servers lack a complete, valid pair of runs.
Equal token counts allow timing comparisons. These checks do not measure answer quality.

| Device | Weights | Mode | 512 · P1 | 4,096 · P1 | 16,384 · P1 | 512 · P4 | 512 · P8 |
|---|---|---|---:|---:|---:|---:|---:|
| GB10 | APEX-I-Balanced-v2 | off | 3/3 | 3/3 | 3/3 | 0/12 | 3/24 |
| GB10 | NVFP4-GGUF | off | 3/3 | 3/3 | 3/3 | 0/12 | 2/24 |
| GB10 | Q8_0 | off | 3/3 | 3/3 | 3/3 | 1/12 | 4/24 |
| RTX 5090 | APEX-I-Balanced-v2 | ple-ram | 3/3 | 3/3 | 3/3 | 3/12 | 3/24 |
| RTX 5090 | NVFP4-GGUF | ple-ram | 3/3 | 3/3 | 3/3 | 0/12 | 2/24 |
| RTX 5090 | Q8_0 | experts-ram | 3/3 | 3/3 | 3/3 | — | — |
| Thor | APEX-I-Balanced-v2 | off | 1/3 | 0/3 | 0/3 | 0/12 | 2/24 |
| Thor | NVFP4-GGUF | off | 0/3 | 0/3 | 0/3 | 1/12 | 1/24 |
| Thor | Q8_0 | off | 1/3 | 0/3 | 0/3 | 2/12 | 2/24 |

**RTX 5090 timing overlap.** Package extraction ran during the third eight-stream burst of patched llama.cpp.
The [concurrent LocalAI API tests](../harness/extended/rtx5090/frontend/README.md) ran separately with no other GPU client observed.
The table retains the standalone sample. Concurrent text hashes also differ between stock and patched runs.
A [separate repeat without package extraction](../harness/extended/rtx5090/README.md#repeats) gave 509.80 total tokens/s for stock and 575.21 for patched.
Six of 24 measured output hashes matched.

**PolyStrata APEX warmup on RTX 5090.** The 512-token single-stream test showed substantial variation after one warmup.
Measured prompt times fell from 779.3 to 206.4 to 74.2 ms. Treat the median as unstable.
A [separate replay](../data/extended/native/rtx5090-polystrata-warmup.jsonl) still varied from 213.4 to 111.4 to 61.5 ms after 12 earlier requests.
The [native runs](../harness/extended/native/README.md) send token IDs directly.

**PolyStrata Q8_0 startup on Thor.** The expert cache grew from 6,393 to 10,240 entries during the first four single-stream requests.
At 512 prompt tokens, measured TTFT ranged from 6.85 to 33.31 seconds.
The [startup record](../harness/extended/native/README.md#thor-q8_0-startup) explains why this scenario cannot establish steady-state performance.

**Ollama Q8_0 on RTX 5090.** The server and runner read 31.6 to 476.8 MiB from storage per measured burst.
The [process counters](../data/extended/rtx5090/ollama/q8/counters.csv) also show swap allocations.

The [Thor HTTP builds](../data/extended/thor/README.md) target SM 110. Their CUDA code differs from the GB10 builds.

**Ollama prompt reuse.** The first 16,384-token tests with APEX reused 2,048 prompt tokens.
The tables exclude those runs. [Ollama on RTX 5090](../data/extended/rtx5090/ollama/README.md) reads embeddings on demand.
Ollama allocates 32,768 tokens per stream. The llama.cpp servers share a 32,768-token pool.

## Coverage

LocalAI includes the HTTP frontend and gRPC backend. Patched llama.cpp runs the server directly with LocalAI patches.
The mode `off` disables drafting. The other modes describe memory placement or an engine setting.

| Device | Engine | Weights | Mode | Interface | Valid scenarios |
|---|---|---|---|---|---:|
| GB10 | [LocalAI](#gb10-apex-i-balanced-v2-off-completions) | APEX-I-Balanced-v2 | off | completions | 5/5 |
| GB10 | [llama.cpp](#gb10-apex-i-balanced-v2-off-completions) | APEX-I-Balanced-v2 | off | completions | 5/5 |
| GB10 | [Ollama](#gb10-apex-i-balanced-v2-off-generate) | APEX-I-Balanced-v2 | off | generate | 4/5 |
| GB10 | [PolyStrata](#gb10-apex-i-balanced-v2-off-native) | APEX-I-Balanced-v2 | off | native | 5/5 |
| GB10 | [Strata](#gb10-balanced-ple-q8-0-off-native) | Balanced+PLE-Q8_0 | off | native | 5/5 |
| GB10 | [Basalt](#gb10-nvfp4-off-native) | NVFP4 | off | native | 4/5 |
| GB10 | [LocalAI](#gb10-nvfp4-gguf-off-completions) | NVFP4-GGUF | off | completions | 5/5 |
| GB10 | [llama.cpp](#gb10-nvfp4-gguf-off-completions) | NVFP4-GGUF | off | completions | 5/5 |
| GB10 | [Ollama](#gb10-nvfp4-gguf-off-generate) | NVFP4-GGUF | off | generate | 5/5 |
| GB10 | [PolyStrata](#gb10-nvfp4-gguf-off-native) | NVFP4-GGUF | off | native | 5/5 |
| GB10 | [LocalAI](#gb10-q8-0-off-completions) | Q8_0 | off | completions | 5/5 |
| GB10 | [llama.cpp](#gb10-q8-0-off-completions) | Q8_0 | off | completions | 5/5 |
| GB10 | [Ollama](#gb10-q8-0-off-generate) | Q8_0 | off | generate | 5/5 |
| GB10 | [PolyStrata](#gb10-q8-0-off-native) | Q8_0 | off | native | 5/5 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-apex-i-balanced-v2-experts-ram-completions) | APEX-I-Balanced-v2 | experts-ram | completions | 1/1 |
| RTX 5090 | [llama.cpp](#rtx5090-apex-i-balanced-v2-experts-ram-completions) | APEX-I-Balanced-v2 | experts-ram | completions | 1/1 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-apex-i-balanced-v2-hc-completions) | APEX-I-Balanced-v2 | hc | completions | 3/3 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-apex-i-balanced-v2-index-completions) | APEX-I-Balanced-v2 | index | completions | 1/1 |
| RTX 5090 | [Ollama](#rtx5090-apex-i-balanced-v2-off-generate) | APEX-I-Balanced-v2 | off | generate | 5/5 |
| RTX 5090 | [PolyStrata](#rtx5090-apex-i-balanced-v2-off-native) | APEX-I-Balanced-v2 | off | native | 5/5 |
| RTX 5090 | [LocalAI](#rtx5090-apex-i-balanced-v2-ple-ram-completions) | APEX-I-Balanced-v2 | ple-ram | completions | 5/5 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-apex-i-balanced-v2-ple-ram-completions) | APEX-I-Balanced-v2 | ple-ram | completions | 5/5 |
| RTX 5090 | [llama.cpp](#rtx5090-apex-i-balanced-v2-ple-ram-completions) | APEX-I-Balanced-v2 | ple-ram | completions | 5/5 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-apex-i-balanced-v2-stream-completions) | APEX-I-Balanced-v2 | stream | completions | 1/1 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-apex-i-balanced-v2-stream20-completions) | APEX-I-Balanced-v2 | stream20 | completions | 1/1 |
| RTX 5090 | [Strata](#rtx5090-balanced-ple-q8-0-off-native) | Balanced+PLE-Q8_0 | off | native | 5/5 |
| RTX 5090 | [Basalt](#rtx5090-nvfp4-off-native) | NVFP4 | off | native | 4/5 |
| RTX 5090 | [Ollama](#rtx5090-nvfp4-gguf-off-generate) | NVFP4-GGUF | off | generate | 5/5 |
| RTX 5090 | [PolyStrata](#rtx5090-nvfp4-gguf-off-native) | NVFP4-GGUF | off | native | 5/5 |
| RTX 5090 | [LocalAI](#rtx5090-nvfp4-gguf-ple-ram-completions) | NVFP4-GGUF | ple-ram | completions | 5/5 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-nvfp4-gguf-ple-ram-completions) | NVFP4-GGUF | ple-ram | completions | 5/5 |
| RTX 5090 | [llama.cpp](#rtx5090-nvfp4-gguf-ple-ram-completions) | NVFP4-GGUF | ple-ram | completions | 5/5 |
| RTX 5090 | [LocalAI](#rtx5090-q8-0-experts-ram-completions-details) | Q8_0 | experts-ram | completions | 3/3 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-q8-0-experts-ram-completions-details) | Q8_0 | experts-ram | completions | 5/5 |
| RTX 5090 | [llama.cpp](#rtx5090-q8-0-experts-ram-completions-details) | Q8_0 | experts-ram | completions | 5/5 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-q8-0-experts-ram7-completions) | Q8_0 | experts-ram7 | completions | 1/1 |
| RTX 5090 | [Ollama](#rtx5090-q8-0-off-generate) | Q8_0 | off | generate | 5/5 |
| RTX 5090 | [PolyStrata](#rtx5090-q8-0-off-native) | Q8_0 | off | native | 4/5 |
| RTX 5090 | [Patched llama.cpp](#rtx5090-q8-0-stream24-completions) | Q8_0 | stream24 | completions | 1/1 |
| AMD Strix Halo (Radeon 8060S) | [Patched llama.cpp](#strix-apex-i-balanced-v2-off-completions) | APEX-I-Balanced-v2 | off | completions | 4/5 |
| AMD Strix Halo (Radeon 8060S) | [llama.cpp](#strix-apex-i-balanced-v2-off-completions) | APEX-I-Balanced-v2 | off | completions | 5/5 |
| Thor | [LocalAI](#thor-apex-i-balanced-v2-off-completions) | APEX-I-Balanced-v2 | off | completions | 5/5 |
| Thor | [llama.cpp](#thor-apex-i-balanced-v2-off-completions) | APEX-I-Balanced-v2 | off | completions | 5/5 |
| Thor | [Ollama](#thor-apex-i-balanced-v2-off-generate) | APEX-I-Balanced-v2 | off | generate | 4/5 |
| Thor | [PolyStrata](#thor-apex-i-balanced-v2-off-native) | APEX-I-Balanced-v2 | off | native | 5/5 |
| Thor | [Strata](#thor-balanced-ple-q8-0-off-native) | Balanced+PLE-Q8_0 | off | native | 5/5 |
| Thor | [LocalAI](#thor-nvfp4-gguf-off-completions) | NVFP4-GGUF | off | completions | 5/5 |
| Thor | [llama.cpp](#thor-nvfp4-gguf-off-completions) | NVFP4-GGUF | off | completions | 5/5 |
| Thor | [Ollama](#thor-nvfp4-gguf-off-generate) | NVFP4-GGUF | off | generate | 5/5 |
| Thor | [PolyStrata](#thor-nvfp4-gguf-off-native) | NVFP4-GGUF | off | native | 5/5 |
| Thor | [LocalAI](#thor-q8-0-off-completions) | Q8_0 | off | completions | 5/5 |
| Thor | [llama.cpp](#thor-q8-0-off-completions) | Q8_0 | off | completions | 5/5 |
| Thor | [Ollama](#thor-q8-0-off-generate) | Q8_0 | off | generate | 5/5 |
| Thor | [PolyStrata](#thor-q8-0-off-native) | Q8_0 | off | native | 5/5 |

A scenario pairs one prompt length with one stream count. The denominator counts recorded scenarios.

The [Thor ARM release of Strata](../harness/extended/native/README.md#arm-builds-and-q8-weights) failed at the first forward pass because it lacked a compatible GPU kernel.
The Thor results use a source build for SM 110. The table omits configurations that never started.

Strata read its lookup table from storage on Thor and the RTX 5090.
The [native placement notes](../harness/extended/native/README.md#placement-and-response-checks-on-the-rtx-5090) describe expert residency and storage use.

Native batch prefill timings depend on how the engine admits requests.
Strata reports overlapping prompt times. Basalt reports prompt times for sequential admissions.
Read these as per-request timings. Use total throughput to evaluate the burst.

[GB10 settings](../data/extended/gb10/README.md) cover unified memory and the LocalAI API.

The [RTX 5090 tests](../harness/extended/rtx5090/README.md) run on a 32 GiB GPU with 23 GiB of host RAM.
For APEX, `ple-ram` keeps the per-layer embedding table in host memory. The experts fit on the GPU.
The `stream` test limits the expert cache to 16 GiB on the GPU and 4 GiB in host memory.
During each measured burst, the process read 3,198 to 4,075 MiB from storage. Peak swap reached 1,015 MiB.
The `stream20` test uses 20 GiB on the GPU and 3 GiB in host memory. Storage reads ranged from 1,276 to 2,520 MiB per measured request.
Both pilots include disk access and cannot isolate the speed of streaming from RAM.
With APEX weights, the `experts-ram` configuration places four expert layers on the CPU.
The `hc` test enables the fused normalization kernel in patch 0097.
The `index` test enables the lightning indexer in patch 0096.
See the [memory samples](../data/extended/rtx5090/memory.csv) and [kernel checks](../data/extended/rtx5090/checks.jsonl).

<a name="gb10-apex-i-balanced-v2-off-completions"></a>

## GB10 · APEX-I-Balanced-v2 · off · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 1,653.69 | 315.51 | 16.07 | 62.22 | 54.29 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 1,643.55 | 314.19 | 17.29 | 57.85 | 51.11 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 2,311.83 | 1,781.18 | 16.35 | 61.17 | 33.22 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 2,303.66 | 1,785.05 | 17.66 | 56.62 | 31.84 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 2,304.31 | 7,169.76 | 16.73 | 59.76 | 13.76 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 2,307.92 | 7,162.06 | 17.90 | 55.86 | 13.55 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 640.93 | 1,071.17 | 28.90 | 34.60 | 108.87 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 583.16 | 1,055.66 | 27.67 | 36.14 | 111.99 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 294.79 | 2,028.12 | 41.67 | 24.00 | 139.27 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 296.62 | 2,013.41 | 39.68 | 25.20 | 143.46 |

[Prefill and decode rates for GB10 · APEX-I-Balanced-v2 · off · completions](../charts/extended/gb10-apex-i-balanced-v2-off-completions.svg)

[Throughput and per-stream decode rates for GB10 · APEX-I-Balanced-v2 · off · completions](../charts/extended/gb10-apex-i-balanced-v2-off-completions-streams.svg)

<a name="gb10-apex-i-balanced-v2-off-generate"></a>

## GB10 · APEX-I-Balanced-v2 · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 1,610.34 | 324.91 | 20.71 | 48.29 | 43.15 |
| Ollama | 4,096 | 1 | 3/3 | 2/3 | — | — | — | — | — |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 2,257.14 | 7,297.36 | 18.19 | 54.98 | 13.31 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 531.62 | 977.39 | 28.57 | 35.00 | 111.35 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 264.80 | 2,051.16 | 42.75 | 23.39 | 136.49 |

[Prefill and decode rates for GB10 · APEX-I-Balanced-v2 · off · generate](../charts/extended/gb10-apex-i-balanced-v2-off-generate.svg)

[Throughput and per-stream decode rates for GB10 · APEX-I-Balanced-v2 · off · generate](../charts/extended/gb10-apex-i-balanced-v2-off-generate-streams.svg)

<a name="gb10-apex-i-balanced-v2-off-native"></a>

## GB10 · APEX-I-Balanced-v2 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 1,111.59 | 502.01 | 28.16 | 35.51 | 31.30 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 1,737.43 | 2,513.91 | 24.74 | 40.41 | 22.63 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 1,731.63 | 10,387.93 | 21.83 | 45.81 | 9.70 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 1,893.63 | 714.31 | 34.24 | 29.24 | 101.37 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 1,967.34 | 1,257.04 | 47.87 | 20.90 | 139.58 |

[Prefill and decode rates for GB10 · APEX-I-Balanced-v2 · off · native](../charts/extended/gb10-apex-i-balanced-v2-off-native.svg)

[Throughput and per-stream decode rates for GB10 · APEX-I-Balanced-v2 · off · native](../charts/extended/gb10-apex-i-balanced-v2-off-native-streams.svg)

<a name="gb10-balanced-ple-q8-0-off-native"></a>

## GB10 · Balanced+PLE-Q8_0 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Strata | 512 | 1 | 3/3 | 3/3 | 1,514.34 | 340.21 | 18.59 | 53.80 | 47.39 |
| Strata | 4,096 | 1 | 3/3 | 3/3 | 1,623.79 | 2,527.17 | 18.87 | 52.99 | 26.00 |
| Strata | 16,384 | 1 | 3/3 | 3/3 | 1,597.66 | 10,268.16 | 19.06 | 52.47 | 10.09 |
| Strata | 512 | 4 | 12/12 | 3/3 | 474.43 | 1,082.14 | 37.42 | 26.73 | 87.81 |
| Strata | 512 | 8 | 24/24 | 3/3 | 241.01 | 2,129.62 | 81.59 | 12.26 | 81.95 |

[Prefill and decode rates for GB10 · Balanced+PLE-Q8_0 · off · native](../charts/extended/gb10-balanced-ple-q8-0-off-native.svg)

[Throughput and per-stream decode rates for GB10 · Balanced+PLE-Q8_0 · off · native](../charts/extended/gb10-balanced-ple-q8-0-off-native-streams.svg)

<a name="gb10-nvfp4-off-native"></a>

## GB10 · NVFP4 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Basalt | 512 | 1 | 3/3 | 3/3 | 2,281.64 | 246.38 | 17.26 | 57.94 | 52.48 |
| Basalt | 4,096 | 1 | 3/3 | 2/3 | — | — | — | — | — |
| Basalt | 16,384 | 1 | 3/3 | 3/3 | 7,272.40 | 2,305.09 | 17.67 | 56.60 | 28.14 |
| Basalt | 512 | 4 | 12/12 | 3/3 | 2,312.58 | 958.78 | 28.42 | 35.18 | 112.02 |
| Basalt | 512 | 8 | 24/24 | 3/3 | 2,305.28 | 1,897.85 | 37.50 | 26.67 | 153.50 |

[Prefill and decode rates for GB10 · NVFP4 · off · native](../charts/extended/gb10-nvfp4-off-native.svg)

[Throughput and per-stream decode rates for GB10 · NVFP4 · off · native](../charts/extended/gb10-nvfp4-off-native-streams.svg)

<a name="gb10-nvfp4-gguf-off-completions"></a>

## GB10 · NVFP4-GGUF · off · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 1,922.93 | 270.88 | 16.93 | 59.06 | 52.70 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 1,932.33 | 267.74 | 17.45 | 57.30 | 51.52 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 2,597.53 | 1,586.09 | 17.21 | 58.10 | 33.91 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 2,597.62 | 1,582.48 | 17.89 | 55.89 | 33.20 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 2,574.34 | 6,429.68 | 17.67 | 56.60 | 14.76 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 2,599.26 | 6,361.55 | 18.21 | 54.92 | 14.76 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 724.86 | 959.28 | 29.04 | 34.44 | 110.55 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 650.44 | 939.96 | 29.08 | 34.40 | 110.80 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 329.94 | 1,804.27 | 41.04 | 24.37 | 145.03 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 326.65 | 1,818.12 | 41.44 | 24.13 | 143.66 |

[Prefill and decode rates for GB10 · NVFP4-GGUF · off · completions](../charts/extended/gb10-nvfp4-gguf-off-completions.svg)

[Throughput and per-stream decode rates for GB10 · NVFP4-GGUF · off · completions](../charts/extended/gb10-nvfp4-gguf-off-completions-streams.svg)

<a name="gb10-nvfp4-gguf-off-generate"></a>

## GB10 · NVFP4-GGUF · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 1,878.66 | 279.83 | 18.16 | 55.08 | 49.51 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 2,550.54 | 1,620.72 | 18.56 | 53.88 | 32.17 |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 2,547.84 | 6,472.67 | 18.88 | 52.97 | 14.41 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 594.90 | 872.79 | 27.71 | 36.09 | 116.53 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 300.90 | 1,815.66 | 40.14 | 24.92 | 147.18 |

[Prefill and decode rates for GB10 · NVFP4-GGUF · off · generate](../charts/extended/gb10-nvfp4-gguf-off-generate.svg)

[Throughput and per-stream decode rates for GB10 · NVFP4-GGUF · off · generate](../charts/extended/gb10-nvfp4-gguf-off-generate-streams.svg)

<a name="gb10-nvfp4-gguf-off-native"></a>

## GB10 · NVFP4-GGUF · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 2,178.72 | 258.26 | 15.06 | 66.41 | 58.99 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 2,892.86 | 1,435.97 | 15.34 | 65.18 | 37.81 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 2,877.87 | 5,713.40 | 15.45 | 64.74 | 16.68 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 2,209.28 | 615.17 | 28.75 | 34.82 | 119.99 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 2,176.87 | 1,137.54 | 43.19 | 23.17 | 154.63 |

[Prefill and decode rates for GB10 · NVFP4-GGUF · off · native](../charts/extended/gb10-nvfp4-gguf-off-native.svg)

[Throughput and per-stream decode rates for GB10 · NVFP4-GGUF · off · native](../charts/extended/gb10-nvfp4-gguf-off-native-streams.svg)

<a name="gb10-q8-0-off-completions"></a>

## GB10 · Q8_0 · off · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 1,475.38 | 353.99 | 18.46 | 54.16 | 47.41 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 1,468.22 | 351.07 | 19.39 | 51.58 | 45.40 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 2,277.68 | 1,807.47 | 18.72 | 53.43 | 30.60 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 2,248.97 | 1,826.64 | 19.51 | 51.25 | 29.74 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 2,259.50 | 7,320.32 | 19.07 | 52.43 | 13.12 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 2,255.33 | 7,326.35 | 19.96 | 50.11 | 12.98 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 605.26 | 1,146.67 | 34.49 | 29.00 | 92.59 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 550.16 | 1,105.04 | 33.94 | 29.47 | 94.86 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 281.23 | 2,148.05 | 48.91 | 20.44 | 121.50 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 279.84 | 2,155.18 | 47.71 | 20.96 | 124.06 |

[Prefill and decode rates for GB10 · Q8_0 · off · completions](../charts/extended/gb10-q8-0-off-completions.svg)

[Throughput and per-stream decode rates for GB10 · Q8_0 · off · completions](../charts/extended/gb10-q8-0-off-completions-streams.svg)

<a name="gb10-q8-0-off-generate"></a>

## GB10 · Q8_0 · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 1,447.17 | 361.01 | 19.53 | 51.21 | 45.11 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 2,198.81 | 1,875.52 | 19.71 | 50.73 | 29.22 |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 2,211.04 | 7,446.30 | 20.07 | 49.82 | 12.79 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 447.92 | 1,154.38 | 33.71 | 29.66 | 93.44 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 259.25 | 2,098.01 | 49.85 | 20.06 | 121.36 |

[Prefill and decode rates for GB10 · Q8_0 · off · generate](../charts/extended/gb10-q8-0-off-generate.svg)

[Throughput and per-stream decode rates for GB10 · Q8_0 · off · generate](../charts/extended/gb10-q8-0-off-generate-streams.svg)

<a name="gb10-q8-0-off-native"></a>

## GB10 · Q8_0 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 1,133.50 | 468.09 | 23.85 | 41.94 | 36.71 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 1,609.11 | 2,668.49 | 23.13 | 43.24 | 22.81 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 1,441.80 | 12,395.91 | 23.14 | 43.21 | 8.45 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 1,735.30 | 796.58 | 37.29 | 26.85 | 92.51 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 1,759.76 | 1,398.52 | 56.49 | 17.71 | 119.70 |

[Prefill and decode rates for GB10 · Q8_0 · off · native](../charts/extended/gb10-q8-0-off-native.svg)

[Throughput and per-stream decode rates for GB10 · Q8_0 · off · native](../charts/extended/gb10-q8-0-off-native-streams.svg)

<a name="rtx5090-apex-i-balanced-v2-experts-ram-completions"></a>

## RTX 5090 · APEX-I-Balanced-v2 · experts-ram · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 3,588.98 | 162.86 | 7.80 | 128.23 | 110.98 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 3,517.33 | 165.89 | 7.72 | 129.53 | 111.64 |

[Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · experts-ram · completions](../charts/extended/rtx5090-apex-i-balanced-v2-experts-ram-completions.svg)

<a name="rtx5090-apex-i-balanced-v2-hc-completions"></a>

## RTX 5090 · APEX-I-Balanced-v2 · hc · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 7,069.28 | 90.48 | 4.10 | 243.92 | 209.48 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,563.99 | 363.20 | 4.22 | 237.17 | 142.42 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,130.79 | 1,371.78 | 4.35 | 230.12 | 66.70 |

[Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · hc · completions](../charts/extended/rtx5090-apex-i-balanced-v2-hc-completions.svg)

<a name="rtx5090-apex-i-balanced-v2-index-completions"></a>

## RTX 5090 · APEX-I-Balanced-v2 · index · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,577.72 | 270.24 | 6.90 | 144.89 | 442.32 |

<a name="rtx5090-apex-i-balanced-v2-off-generate"></a>

## RTX 5090 · APEX-I-Balanced-v2 · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 842.07 | 709.60 | 5.82 | 171.70 | 87.93 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 1,148.43 | 3,849.70 | 6.23 | 160.47 | 27.33 |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 1,708.94 | 9,601.49 | 5.74 | 174.23 | 12.39 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 680.04 | 756.95 | 11.71 | 85.43 | 230.14 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 425.41 | 1,301.23 | 31.14 | 32.13 | 194.30 |

[Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · off · generate](../charts/extended/rtx5090-apex-i-balanced-v2-off-generate.svg)

[Throughput and per-stream decode rates for RTX 5090 · APEX-I-Balanced-v2 · off · generate](../charts/extended/rtx5090-apex-i-balanced-v2-off-generate-streams.svg)

<a name="rtx5090-apex-i-balanced-v2-off-native"></a>

## RTX 5090 · APEX-I-Balanced-v2 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 2,480.62 | 214.28 | 4.79 | 208.69 | 155.56 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 13,057.06 | 320.15 | 4.11 | 243.50 | 148.92 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 12,390.53 | 1,328.33 | 4.27 | 234.17 | 68.43 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 8,491.09 | 290.92 | 8.40 | 119.22 | 377.23 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 8,842.86 | 302.04 | 11.05 | 90.55 | 607.16 |

[Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · off · native](../charts/extended/rtx5090-apex-i-balanced-v2-off-native.svg)

[Throughput and per-stream decode rates for RTX 5090 · APEX-I-Balanced-v2 · off · native](../charts/extended/rtx5090-apex-i-balanced-v2-off-native-streams.svg)

<a name="rtx5090-apex-i-balanced-v2-ple-ram-completions"></a>

## RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 7,143.85 | 91.43 | 4.09 | 244.71 | 209.37 |
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 6,494.08 | 97.97 | 4.11 | 243.54 | 205.93 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 5,757.60 | 107.48 | 4.43 | 225.50 | 189.93 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 12,401.97 | 370.79 | 4.21 | 237.29 | 141.26 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,699.24 | 361.21 | 4.22 | 237.04 | 142.62 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,236.66 | 376.34 | 4.59 | 217.69 | 133.36 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 13,690.87 | 1,326.78 | 4.33 | 231.12 | 68.12 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,694.03 | 1,317.70 | 4.32 | 231.24 | 68.55 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,658.94 | 1,321.84 | 4.70 | 212.77 | 66.68 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 2,475.16 | 209.70 | 6.93 | 144.20 | 463.22 |
| Patched llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,543.87 | 272.15 | 6.91 | 144.70 | 445.23 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,536.30 | 270.79 | 7.83 | 127.68 | 405.03 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 1,522.47 | 444.20 | 9.57 | 104.45 | 598.43 |
| Patched llama.cpp | 512 | 8 | 24/24 | 3/3 | 1,312.83 | 567.61 | 9.43 | 106.16 | 582.98 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 1,382.25 | 556.93 | 11.78 | 84.92 | 496.43 |

[Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions](../charts/extended/rtx5090-apex-i-balanced-v2-ple-ram-completions.svg)

[Throughput and per-stream decode rates for RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions](../charts/extended/rtx5090-apex-i-balanced-v2-ple-ram-completions-streams.svg)

<a name="rtx5090-apex-i-balanced-v2-stream-completions"></a>

## RTX 5090 · APEX-I-Balanced-v2 · stream · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 196.59 | 2,683.42 | 12.62 | 79.26 | 30.77 |

[Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · stream · completions](../charts/extended/rtx5090-apex-i-balanced-v2-stream-completions.svg)

<a name="rtx5090-apex-i-balanced-v2-stream20-completions"></a>

## RTX 5090 · APEX-I-Balanced-v2 · stream20 · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 444.37 | 1,172.43 | 7.16 | 139.70 | 61.49 |

[Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · stream20 · completions](../charts/extended/rtx5090-apex-i-balanced-v2-stream20-completions.svg)

<a name="rtx5090-balanced-ple-q8-0-off-native"></a>

## RTX 5090 · Balanced+PLE-Q8_0 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Strata | 512 | 1 | 3/3 | 3/3 | 743.54 | 689.44 | 6.17 | 161.98 | 84.64 |
| Strata | 4,096 | 1 | 3/3 | 3/3 | 941.05 | 4,355.93 | 6.26 | 159.79 | 24.65 |
| Strata | 16,384 | 1 | 3/3 | 3/3 | 2,048.15 | 8,008.08 | 6.47 | 154.54 | 14.49 |
| Strata | 512 | 4 | 12/12 | 3/3 | 612.00 | 837.81 | 11.66 | 85.74 | 221.22 |
| Strata | 512 | 8 | 24/24 | 3/3 | 470.80 | 1,089.63 | 25.03 | 39.96 | 238.29 |

[Prefill and decode rates for RTX 5090 · Balanced+PLE-Q8_0 · off · native](../charts/extended/rtx5090-balanced-ple-q8-0-off-native.svg)

[Throughput and per-stream decode rates for RTX 5090 · Balanced+PLE-Q8_0 · off · native](../charts/extended/rtx5090-balanced-ple-q8-0-off-native-streams.svg)

<a name="rtx5090-nvfp4-off-native"></a>

## RTX 5090 · NVFP4 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Basalt | 512 | 1 | 3/3 | 3/3 | 8,037.68 | 68.32 | 3.01 | 332.38 | 283.73 |
| Basalt | 4,096 | 1 | 3/3 | 2/3 | — | — | — | — | — |
| Basalt | 16,384 | 1 | 3/3 | 3/3 | 39,651.50 | 420.42 | 3.13 | 319.61 | 156.56 |
| Basalt | 512 | 4 | 12/12 | 3/3 | 8,278.10 | 257.92 | 4.63 | 215.89 | 606.20 |
| Basalt | 512 | 8 | 24/24 | 3/3 | 8,325.20 | 507.25 | 5.86 | 170.79 | 819.71 |

[Prefill and decode rates for RTX 5090 · NVFP4 · off · native](../charts/extended/rtx5090-nvfp4-off-native.svg)

[Throughput and per-stream decode rates for RTX 5090 · NVFP4 · off · native](../charts/extended/rtx5090-nvfp4-off-native-streams.svg)

<a name="rtx5090-nvfp4-gguf-off-generate"></a>

## RTX 5090 · NVFP4-GGUF · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 1,406.39 | 370.48 | 6.07 | 164.70 | 113.97 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 1,867.16 | 2,206.26 | 6.35 | 157.45 | 42.30 |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 2,291.43 | 7,183.51 | 6.44 | 155.25 | 15.99 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 482.72 | 1,518.67 | 11.09 | 90.15 | 185.53 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 765.03 | 723.10 | 15.06 | 66.43 | 383.13 |

[Prefill and decode rates for RTX 5090 · NVFP4-GGUF · off · generate](../charts/extended/rtx5090-nvfp4-gguf-off-generate.svg)

[Throughput and per-stream decode rates for RTX 5090 · NVFP4-GGUF · off · generate](../charts/extended/rtx5090-nvfp4-gguf-off-generate-streams.svg)

<a name="rtx5090-nvfp4-gguf-off-native"></a>

## RTX 5090 · NVFP4-GGUF · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 7,664.67 | 69.93 | 4.30 | 232.69 | 207.88 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 14,654.74 | 282.67 | 4.38 | 228.23 | 152.47 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 14,631.18 | 1,121.36 | 4.39 | 227.68 | 76.23 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 8,812.81 | 265.59 | 7.80 | 128.41 | 407.74 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 9,061.95 | 301.00 | 10.93 | 91.54 | 606.13 |

[Prefill and decode rates for RTX 5090 · NVFP4-GGUF · off · native](../charts/extended/rtx5090-nvfp4-gguf-off-native.svg)

[Throughput and per-stream decode rates for RTX 5090 · NVFP4-GGUF · off · native](../charts/extended/rtx5090-nvfp4-gguf-off-native-streams.svg)

<a name="rtx5090-nvfp4-gguf-ple-ram-completions"></a>

## RTX 5090 · NVFP4-GGUF · ple-ram · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 7,946.61 | 82.14 | 4.59 | 217.76 | 189.65 |
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 7,106.87 | 88.47 | 4.64 | 215.65 | 190.38 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 7,752.88 | 83.73 | 5.00 | 199.98 | 177.88 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 14,180.37 | 326.41 | 4.78 | 209.26 | 137.14 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 13,467.08 | 338.41 | 4.71 | 212.11 | 136.25 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 14,062.22 | 327.78 | 5.12 | 195.24 | 130.69 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 15,561.72 | 1,160.28 | 4.81 | 207.78 | 72.23 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 15,577.68 | 1,161.54 | 4.90 | 204.04 | 71.83 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 15,430.90 | 1,170.16 | 5.27 | 189.88 | 69.51 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 2,669.31 | 195.80 | 7.52 | 132.93 | 436.66 |
| Patched llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,866.30 | 245.30 | 7.26 | 137.82 | 437.20 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,876.40 | 254.72 | 7.91 | 126.47 | 406.39 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 1,477.25 | 409.51 | 10.10 | 99.02 | 591.16 |
| Patched llama.cpp | 512 | 8 | 24/24 | 3/3 | 1,541.88 | 496.97 | 9.64 | 103.84 | 587.35 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 1,528.79 | 502.61 | 12.00 | 83.42 | 501.95 |

[Prefill and decode rates for RTX 5090 · NVFP4-GGUF · ple-ram · completions](../charts/extended/rtx5090-nvfp4-gguf-ple-ram-completions.svg)

[Throughput and per-stream decode rates for RTX 5090 · NVFP4-GGUF · ple-ram · completions](../charts/extended/rtx5090-nvfp4-gguf-ple-ram-completions-streams.svg)

<a name="rtx5090-q8-0-experts-ram-completions-details"></a>

## RTX 5090 · Q8_0 · experts-ram · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 812.23 | 649.15 | 12.99 | 76.98 | 56.14 |
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 679.85 | 769.72 | 48.01 | 20.83 | 18.72 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 771.85 | 680.44 | 47.79 | 20.92 | 18.96 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 1,115.61 | 3,712.03 | 12.94 | 77.30 | 23.60 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 975.97 | 4,235.38 | 29.71 | 33.66 | 17.31 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 1,132.41 | 3,653.82 | 37.55 | 26.63 | 15.37 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 2,060.00 | 8,072.15 | 13.56 | 73.73 | 13.10 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 2,055.37 | 8,117.52 | 33.35 | 29.98 | 10.82 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 2,076.13 | 8,008.33 | 32.85 | 30.44 | 10.51 |
| Patched llama.cpp | 512 | 4 | 12/12 | 3/3 | 519.34 | 1,082.17 | 67.59 | 14.79 | 52.96 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 548.75 | 1,021.39 | 72.17 | 13.86 | 50.34 |
| Patched llama.cpp | 512 | 8 | 24/24 | 3/3 | 383.18 | 1,552.39 | 83.36 | 12.00 | 84.17 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 372.73 | 1,626.97 | 84.94 | 11.77 | 82.28 |

[Prefill and decode rates for RTX 5090 · Q8_0 · experts-ram · completions](../charts/extended/rtx5090-q8-0-experts-ram-completions.svg)

[Throughput and per-stream decode rates for RTX 5090 · Q8_0 · experts-ram · completions](../charts/extended/rtx5090-q8-0-experts-ram-completions-streams.svg)

<a name="rtx5090-q8-0-experts-ram7-completions"></a>

## RTX 5090 · Q8_0 · experts-ram7 · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 680.12 | 769.55 | 23.19 | 43.13 | 34.46 |

[Prefill and decode rates for RTX 5090 · Q8_0 · experts-ram7 · completions](../charts/extended/rtx5090-q8-0-experts-ram7-completions.svg)

<a name="rtx5090-q8-0-off-generate"></a>

## RTX 5090 · Q8_0 · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 464.34 | 1,139.07 | 46.56 | 21.48 | 18.20 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 819.97 | 5,060.89 | 40.86 | 24.47 | 13.40 |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 1,120.75 | 14,642.45 | 42.26 | 23.66 | 6.40 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 280.59 | 2,983.12 | 67.40 | 14.84 | 42.58 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 132.75 | 4,674.28 | 96.81 | 10.33 | 60.28 |

[Prefill and decode rates for RTX 5090 · Q8_0 · off · generate](../charts/extended/rtx5090-q8-0-off-generate.svg)

[Throughput and per-stream decode rates for RTX 5090 · Q8_0 · off · generate](../charts/extended/rtx5090-q8-0-off-generate-streams.svg)

<a name="rtx5090-q8-0-off-native"></a>

## RTX 5090 · Q8_0 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 752.72 | 683.81 | 8.63 | 115.92 | 69.60 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 902.18 | 4,548.33 | 6.78 | 147.59 | 23.90 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 2,139.94 | 7,733.41 | 8.39 | 119.19 | 14.43 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 5,037.04 | 824.42 | 13.02 | 76.91 | 206.86 |
| PolyStrata | 512 | 8 | 24/24 | 2/3 | — | — | — | — | — |

[Prefill and decode rates for RTX 5090 · Q8_0 · off · native](../charts/extended/rtx5090-q8-0-off-native.svg)

[Throughput and per-stream decode rates for RTX 5090 · Q8_0 · off · native](../charts/extended/rtx5090-q8-0-off-native-streams.svg)

<a name="rtx5090-q8-0-stream24-completions"></a>

## RTX 5090 · Q8_0 · stream24 · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 114.70 | 4,480.94 | 18.73 | 53.40 | 18.66 |

[Prefill and decode rates for RTX 5090 · Q8_0 · stream24 · completions](../charts/extended/rtx5090-q8-0-stream24-completions.svg)

<a name="strix-apex-i-balanced-v2-off-completions"></a>

## AMD Strix Halo (Radeon 8060S) · APEX-I-Balanced-v2 · off · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 1,041.12 | 493.31 | 20.34 | 49.16 | 41.60 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 1,021.88 | 502.09 | 20.51 | 48.77 | 41.20 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 1,182.20 | 3,468.46 | 21.13 | 47.33 | 20.80 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 1,157.61 | 3,542.15 | 21.47 | 46.57 | 20.46 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 1,080.37 | 15,177.93 | 22.80 | 43.85 | 7.08 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 1,065.47 | 15,420.21 | 22.88 | 43.70 | 6.99 |
| Patched llama.cpp | 512 | 4 | 12/12 | 3/3 | 304.24 | 1,685.36 | 32.90 | 30.40 | 87.30 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 277.62 | 1,914.19 | 35.67 | 28.03 | 79.42 |
| Patched llama.cpp | 512 | 8 | 24/24 | 2/3 | — | — | — | — | — |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 173.53 | 3,686.26 | 55.38 | 18.06 | 96.31 |

[Prefill and decode rates for AMD Strix Halo (Radeon 8060S) · APEX-I-Balanced-v2 · off · completions](../charts/extended/strix-apex-i-balanced-v2-off-completions.svg)

[Throughput and per-stream decode rates for AMD Strix Halo (Radeon 8060S) · APEX-I-Balanced-v2 · off · completions](../charts/extended/strix-apex-i-balanced-v2-off-completions-streams.svg)

<a name="thor-apex-i-balanced-v2-off-completions"></a>

## Thor · APEX-I-Balanced-v2 · off · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 906.79 | 568.45 | 19.23 | 51.99 | 42.54 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 906.48 | 567.43 | 20.28 | 49.30 | 40.82 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 1,176.03 | 3,492.28 | 19.55 | 51.14 | 21.40 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 1,168.96 | 3,510.69 | 20.58 | 48.59 | 20.89 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 1,135.91 | 14,471.37 | 20.36 | 49.12 | 7.51 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 1,136.27 | 14,458.31 | 21.27 | 47.03 | 7.46 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 364.10 | 1,941.23 | 35.08 | 28.51 | 80.02 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 298.73 | 1,719.67 | 34.58 | 28.91 | 82.31 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 161.18 | 3,708.26 | 55.09 | 18.15 | 95.19 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 179.93 | 3,789.08 | 52.94 | 18.89 | 96.35 |

[Prefill and decode rates for Thor · APEX-I-Balanced-v2 · off · completions](../charts/extended/thor-apex-i-balanced-v2-off-completions.svg)

[Throughput and per-stream decode rates for Thor · APEX-I-Balanced-v2 · off · completions](../charts/extended/thor-apex-i-balanced-v2-off-completions-streams.svg)

<a name="thor-apex-i-balanced-v2-off-generate"></a>

## Thor · APEX-I-Balanced-v2 · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 902.66 | 573.73 | 20.22 | 49.47 | 40.76 |
| Ollama | 4,096 | 1 | 3/3 | 2/3 | — | — | — | — | — |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 1,205.03 | 13,641.36 | 21.45 | 46.62 | 7.83 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 313.48 | 1,643.91 | 34.48 | 29.00 | 85.03 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 153.31 | 3,435.91 | 51.84 | 19.29 | 101.95 |

[Prefill and decode rates for Thor · APEX-I-Balanced-v2 · off · generate](../charts/extended/thor-apex-i-balanced-v2-off-generate.svg)

[Throughput and per-stream decode rates for Thor · APEX-I-Balanced-v2 · off · generate](../charts/extended/thor-apex-i-balanced-v2-off-generate-streams.svg)

<a name="thor-apex-i-balanced-v2-off-native"></a>

## Thor · APEX-I-Balanced-v2 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 1,033.72 | 522.57 | 18.77 | 53.28 | 43.85 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 1,237.39 | 3,335.05 | 19.06 | 52.45 | 22.22 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 1,213.08 | 13,529.12 | 19.00 | 52.64 | 8.03 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 1,017.59 | 1,284.06 | 37.77 | 26.55 | 84.19 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 1,018.50 | 2,317.33 | 59.19 | 16.91 | 104.12 |

[Prefill and decode rates for Thor · APEX-I-Balanced-v2 · off · native](../charts/extended/thor-apex-i-balanced-v2-off-native.svg)

[Throughput and per-stream decode rates for Thor · APEX-I-Balanced-v2 · off · native](../charts/extended/thor-apex-i-balanced-v2-off-native-streams.svg)

<a name="thor-balanced-ple-q8-0-off-native"></a>

## Thor · Balanced+PLE-Q8_0 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Strata | 512 | 1 | 3/3 | 3/3 | 828.61 | 619.34 | 23.66 | 42.27 | 35.32 |
| Strata | 4,096 | 1 | 3/3 | 3/3 | 905.17 | 4,529.43 | 24.03 | 41.62 | 16.88 |
| Strata | 16,384 | 1 | 3/3 | 3/3 | 895.67 | 18,306.86 | 23.99 | 41.68 | 6.00 |
| Strata | 512 | 4 | 12/12 | 3/3 | 246.35 | 2,080.56 | 57.16 | 17.49 | 54.89 |
| Strata | 512 | 8 | 24/24 | 3/3 | 125.56 | 4,081.93 | 108.48 | 9.22 | 57.39 |

[Prefill and decode rates for Thor · Balanced+PLE-Q8_0 · off · native](../charts/extended/thor-balanced-ple-q8-0-off-native.svg)

[Throughput and per-stream decode rates for Thor · Balanced+PLE-Q8_0 · off · native](../charts/extended/thor-balanced-ple-q8-0-off-native-streams.svg)

<a name="thor-nvfp4-gguf-off-completions"></a>

## Thor · NVFP4-GGUF · off · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 937.68 | 550.37 | 23.76 | 42.09 | 35.78 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 894.96 | 574.47 | 25.43 | 39.32 | 33.65 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 1,175.59 | 3,491.42 | 23.91 | 41.83 | 19.61 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 1,174.89 | 3,493.35 | 25.84 | 38.70 | 18.88 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 1,143.56 | 14,374.52 | 24.77 | 40.37 | 7.30 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 1,141.03 | 14,450.59 | 26.59 | 37.60 | 7.18 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 303.75 | 1,831.09 | 38.90 | 25.71 | 74.86 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 311.70 | 1,948.59 | 37.87 | 26.40 | 76.03 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 213.41 | 3,640.18 | 56.51 | 17.70 | 94.29 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 178.22 | 3,788.31 | 55.09 | 18.15 | 94.76 |

[Prefill and decode rates for Thor · NVFP4-GGUF · off · completions](../charts/extended/thor-nvfp4-gguf-off-completions.svg)

[Throughput and per-stream decode rates for Thor · NVFP4-GGUF · off · completions](../charts/extended/thor-nvfp4-gguf-off-completions-streams.svg)

<a name="thor-nvfp4-gguf-off-generate"></a>

## Thor · NVFP4-GGUF · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 921.29 | 562.20 | 25.52 | 39.19 | 33.65 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 1,233.75 | 3,335.13 | 25.93 | 38.57 | 19.31 |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 1,195.12 | 13,754.41 | 26.74 | 37.40 | 7.46 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 314.31 | 1,640.77 | 36.57 | 27.34 | 81.44 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 150.64 | 3,515.98 | 53.07 | 18.85 | 99.61 |

[Prefill and decode rates for Thor · NVFP4-GGUF · off · generate](../charts/extended/thor-nvfp4-gguf-off-generate.svg)

[Throughput and per-stream decode rates for Thor · NVFP4-GGUF · off · generate](../charts/extended/thor-nvfp4-gguf-off-generate-streams.svg)

<a name="thor-nvfp4-gguf-off-native"></a>

## Thor · NVFP4-GGUF · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 706.89 | 750.23 | 17.32 | 57.75 | 43.40 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 1,008.22 | 4,087.82 | 17.73 | 56.40 | 20.17 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 982.48 | 16,699.35 | 17.83 | 56.09 | 6.75 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 711.01 | 1,818.49 | 39.99 | 25.14 | 74.28 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 686.91 | 3,323.04 | 68.16 | 14.70 | 85.12 |

[Prefill and decode rates for Thor · NVFP4-GGUF · off · native](../charts/extended/thor-nvfp4-gguf-off-native.svg)

[Throughput and per-stream decode rates for Thor · NVFP4-GGUF · off · native](../charts/extended/thor-nvfp4-gguf-off-native-streams.svg)

<a name="thor-q8-0-off-completions"></a>

## Thor · Q8_0 · off · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 942.28 | 547.87 | 22.32 | 44.79 | 37.83 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 935.69 | 548.91 | 23.26 | 42.99 | 36.53 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 1,266.36 | 3,244.19 | 22.62 | 44.21 | 20.94 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 1,261.33 | 3,253.33 | 23.46 | 42.62 | 20.53 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 1,224.34 | 13,431.25 | 23.35 | 42.83 | 7.80 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 1,223.04 | 13,441.61 | 24.43 | 40.93 | 7.74 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 407.38 | 1,754.16 | 41.05 | 24.36 | 75.00 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 331.43 | 1,812.29 | 40.68 | 24.58 | 73.14 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 195.56 | 3,459.90 | 58.93 | 16.97 | 93.20 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 193.56 | 3,485.51 | 60.94 | 16.41 | 92.36 |

[Prefill and decode rates for Thor · Q8_0 · off · completions](../charts/extended/thor-q8-0-off-completions.svg)

[Throughput and per-stream decode rates for Thor · Q8_0 · off · completions](../charts/extended/thor-q8-0-off-completions-streams.svg)

<a name="thor-q8-0-off-generate"></a>

## Thor · Q8_0 · off · generate

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 932.06 | 555.49 | 23.49 | 42.58 | 36.14 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 1,331.49 | 3,088.18 | 23.58 | 42.41 | 21.01 |
| Ollama | 16,384 | 1 | 3/3 | 3/3 | 1,301.64 | 12,630.66 | 24.33 | 41.11 | 8.14 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 322.72 | 1,598.44 | 40.48 | 24.71 | 76.02 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 160.55 | 3,323.94 | 59.09 | 16.93 | 94.63 |

[Prefill and decode rates for Thor · Q8_0 · off · generate](../charts/extended/thor-q8-0-off-generate.svg)

[Throughput and per-stream decode rates for Thor · Q8_0 · off · generate](../charts/extended/thor-q8-0-off-generate-streams.svg)

<a name="thor-q8-0-off-native"></a>

## Thor · Q8_0 · off · native

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 311.64 | 16,663.21 | 21.91 | 45.65 | 6.58 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 1,444.08 | 2,860.93 | 20.98 | 47.67 | 23.10 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 1,457.82 | 11,286.79 | 20.96 | 47.72 | 9.19 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 1,323.85 | 998.26 | 39.46 | 25.39 | 85.27 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 1,324.19 | 1,798.62 | 59.62 | 16.78 | 109.27 |

[Prefill and decode rates for Thor · Q8_0 · off · native](../charts/extended/thor-q8-0-off-native.svg)

[Throughput and per-stream decode rates for Thor · Q8_0 · off · native](../charts/extended/thor-q8-0-off-native-streams.svg)
