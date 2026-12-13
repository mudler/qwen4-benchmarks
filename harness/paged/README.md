# Replay the 35 serving cases

The [case map](../config/base-cells.json) specifies the token pools, slot counts and traces.
The short bursts use 128 input and 128 output tokens per request. Busy bursts start when every incumbent stream has returned text and none has finished.
The client runs one untimed warmup per case. It primes warm prefixes serially and sends a probe after overload and recovery.

## Rebuild the traces

Run from the repository root with Python 3.11 or later and `tokenizers==0.22.1`.
Set `WORK` to an empty working directory. Five synthetic fixtures preserve the original arrival schedule.
The generator builds the other 21 files from seeded word lists and verifies every SHA-256 digest.
The [manifest](traces.sha256) covers all 26 files, including traces that several cases share.

```sh
curl -fsSL https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/resolve/be0314cb8e869650794a139c336a62af475ec561/tokenizer/tokenizer.json -o "$WORK/tokenizer.json"
python3 harness/paged/workload.py "$WORK/tokenizer.json" "$WORK/traces"
```

## Audit a run

The audit reads the [HTTP replay client's](../bench/client.py) phase records, exact request bodies, server prefill counts and cell summaries.
It verifies the requested schedule, lengths and generation controls. A case only receives speed metrics if all three HTTP configurations pass.
The tests exercise the cap and group checks. The report generator reads the committed CSVs.

```sh
python3 harness/paged/audit.py "$WORK/raw" "$WORK/traces" "$WORK/audit.csv" --requests "$WORK/requests.csv"
python3 -B -m unittest discover -s harness/paged
python3 -B harness/paged/verify.py data/paged/gb10.csv data/paged/gb10-requests.csv
python3 -B harness/paged/report.py
```

Raw logs and generated text stay out of the report. The CSV gives one row per case and configuration.
`completed` counts normal stream endings. `at_cap` additionally requires exact token counts.
`loops` counts flagged responses, including partial responses. The counts can overlap.
The `reason` column records all applicable exclusions. Only `matched` rows have speed metrics.
The optional request CSV includes trace, incumbent, priming and probe records.
A zero in a reported token column means the server returned zero. An empty field means it omitted the count.
Only matched traces include request timing. Divide the sum of their output tokens by one copy of the shared wall time to recover throughput.
The inter-chunk statistics cover the measured burst. P99 uses the nearest rank.

## GB10 provenance

The [GB10 report](../../reports/paged.md#gb10) audits a prior run with the same traces.
The original client used a GGUF vocabulary pack. Its prompt lengths match the regenerated counts in every case.
All three HTTP configurations use the [I-Balanced v2 weights](https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF/tree/17f573d037559d453433d03d220db4be3222565b).
The CSV also preserves counts from separate Ollama and Strata tests. Strata used its Balanced model and Q8_0 embedding table.

| Verified GB10 file | SHA-256 |
|---|---|
| APEX I-Balanced v2 | `09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0` |
| Stock llama-server | `099a48f1bf24044a65112fd470e0b8962dc37e0d16370ed684b82c20e9afd75c` |
| LocalAI | `9cf77283a9cfa00a61232c5cd521a1e21ee26eec8884d44c35462103801eff75` |
| LocalAI gRPC backend | `72a1cbd88b6b2f16e9986c4cefa948e08a025d7c2e06c82e4b87497a1e7691a9` |

## Run the three configurations on an RTX 5090

Use the [stock and LocalAI build instructions](../extended/rtx5090/README.md) to prepare the binaries, runtime dependencies and `v2.gguf` in the same working directory as `tokenizer.json`.
Record the binary hashes before the run. The runner checks these hashes, the weights, tokenizer, traces and dynamic libraries.
Use a dedicated GPU. The runner stops on a conflicting process and excludes samples with one or more cores of other CPU activity.

```sh
ROOT=$PWD
cd "$WORK"
python3 - <<'PY' > pins.json
import hashlib, json
files = ["native/bin/llama-server", "gen/grpc-server", "local-ai"]
files += [f"{d}/bin/lib{name}.so" for d in ("native", "build") for name in ("llama", "ggml-cuda")]
pins = {}
for path in files:
    with open(path, "rb") as f:
        pins[path] = hashlib.file_digest(f, "sha256").hexdigest()
print(json.dumps(pins))
PY
python3 -B "$ROOT/harness/paged/run.py" traces raw pins.json
python3 -B "$ROOT/harness/paged/audit.py" raw traces audit.csv --requests requests.csv
python3 -B "$ROOT/harness/paged/verify.py" audit.csv requests.csv
python3 -B "$ROOT/harness/paged/startups.py" raw startups.csv
```

The runner groups cases by slot count and pool size. It starts a fresh server for each prefix, pressure and recovery test.
It rotates the engine order across groups. Each server handles a load probe and each case includes a warmup.
The RTX 5090 configurations disable drafting. All use a logical batch of 2,048 tokens.
At 16 or 32 slots the physical microbatch is 256 tokens for all engines. At fewer slots it is 2,048.
The initial 16-slot stock launch ran out of GPU memory before sending requests. The published runner applies the smaller microbatch from the start. Both LocalAI configurations set the prefill budget to zero.
The 139,264-token pool in `4k-fit-P32` needs more memory. Only that case places the experts of five layers in host RAM.
The startup CSV shows requested compute memory on allocation failures and the actual allocation on successful starts.
The on configuration enables paging with preemption. The off configuration disables paging.
Both use the same [base model configuration](../extended/rtx5090/qwen4.yaml).
The runner checks the actual slot count, unified KV pool, batch sizes, offload and LocalAI paging mode before measurement.
Use `--cells short-P1` for one complete triplet. Use a new output directory for each additional repetition and increment `--rep`.

## Repeat selected cases

The targeted RTX 5090 series uses the first sweep plus two additional runs.
The single-slot cases run in the same order each time. The runner rotates the order of the three engine configurations. In the 16-slot group the second and third runs skip the busy cases between the short burst and the idle case.
Read the idle results with that change in mind. Run the following in the same working directory after the full sweep.

```sh
for r in 1 2; do
    python3 -B "$ROOT/harness/paged/run.py" traces "r$r" pins.json --rep "$r" \
      --cells short-P1 long-16384 long-32768 long-4096 long-65536 short-P16 idle-P16-N16
    python3 -B "$ROOT/harness/paged/audit.py" "r$r" traces "r$r.csv" --requests "r$r-requests.csv"
    python3 -B "$ROOT/harness/paged/verify.py" "r$r.csv" "r$r-requests.csv"
done
python3 -B "$ROOT/harness/paged/startups.py" --repeats . repeat-startups.csv
```
