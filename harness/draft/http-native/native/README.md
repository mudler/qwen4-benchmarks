# Qwen4 native drafting comparison

Follow the [native engine setup](../../../extended/native/README.md) to obtain the pinned executables, tokenizer, token IDs and verified model files. Copy these scripts into the working directory. Reuse the same 12 single-stream prompts and the four batches per concurrency level. The MTP arm for Strata requires [Qwen4-35B-A3B-MTP.strata](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/tree/be0314cb8e869650794a139c336a62af475ec561) beside the Balanced and PLE files.

```sh
set -eu
echo '6183f3b32eb56b3b2b0e946f277959ef0fd58e098aa4cda51ebf683c47040e4b  ids.json' | sha256sum -c -
echo 'a88c15d27b271bb379ff03755c49bea761d5c17ec55ddb0b3ef36e1a3eebcbc2  Qwen4-35B-A3B-MTP.strata' | sha256sum -c -
export DEVICE=rtx5090
GGUF=Qwen4-35B-A3B-APEX-I-Balanced.gguf bash paired.sh polystrata
bash paired.sh basalt
bash paired.sh strata
python3 check.py tokenizer.json results/*/p*.jsonl >native.jsonl
```

For GB10, use DEVICE=gb10 with the ARM executables. For Thor, set DEVICE=thor and follow the source build for SM 110. Skip Basalt on Thor. To run PolyStrata with Q8_0, set WEIGHTS=Q8_0 and GGUF to the first shard.

The engine starts once for each concurrency and mode. Each cell has one warmup, then three measured requests or bursts. When serving concurrent requests, each burst contains four or eight distinct prompts. Greedy generation uses seed 1 and a limit of 128 output tokens. Context capacity is set to 32,768 and KV precision to FP16. Native timing starts before sending token IDs. TTFT ends on the first token. Client decode speed divides the remaining output token count by time between the first and last token. The checker verifies each slot's output count and hashes the detokenized UTF-8 bytes.

## Proposal counts

- PolyStrata uses the APEX or Q8_0 file's embedded MTP head. Its single-stream window holds the current token and up to three drafts. Lookup stays off. The concurrent path uses `--batch-mtp=on`. The [batch scheduler](https://github.com/simplexai-labs/PolyStrata/blob/88dcc0ab182b7d8c4f74eea74d8712d57bbb4d9d/engine/src/poly/main.cpp#L3219-L3241) can offer one draft per active slot per step. The slot budget can reduce the number of offers.
- Basalt uses the NVFP4 pack with the MTP drafter selected explicitly. The four-token verification window permits at most three proposals. Suffix lookup and prompt caching are disabled.
- Strata uses its separate MTP file with `--spec 3` and no lookup. Its [batch implementation](https://github.com/Niko1221/Strata/blob/3f72fa282604d2405e00a73c928c5076bc0c0df0/engine/src/q4lite/q4_serve_batch.hpp#L16) limits MTP to single-request operation. The script skips MTP at four and eight streams.

The proposal cap does not imply that each round offers three drafts. The checker reads offered and accepted counts from DONE. It associates admission with BADM and adds the per-slot counts from BDONE. PolyStrata reports checked and kept counts in a named field. Basalt sends accepted and offered counts in positional fields. The off arm fails verification if any draft is reported. An MTP request with zero proposals gets status inactive. Repeated output patterns get status degenerate. Keep raw logs private.

To test PolyStrata on the two verified Q8_0 shards from the native engine setup, keep both files together and run `WEIGHTS=Q8_0 GGUF=Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf bash paired.sh polystrata` with DEVICE set. Re-run the checker over the results directory.

Run `python3 residency.py native.jsonl results >residency.csv` after the native checker. The PolyStrata startup log gives the number of routed experts in GPU memory when the server loads. This count can change during generation.
