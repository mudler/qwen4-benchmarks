#!/usr/bin/env bash
set -u
bench=${BENCH:-bench.py}
model=Q8_0/Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf
for arm in stockram ram; do
    python "$bench" "$arm" --name "q8-repeat-$arm" --model "$model" --cpu 9 --lengths 512 4096 16384
done
python "$bench" ram --name q8-ram7 --model "$model" --cpu 7 --lengths 512
for arm in ram stockram; do
    for slots in 4 8; do
        python "$bench" "$arm" --name "q8-$arm-p$slots" --model "$model" --cpu 9 --slots "$slots" --lengths 512
    done
done
