#!/usr/bin/env bash
set -eu
mkdir -p Q8_0
while read -r sha file;do
    curl -fsSL --retry 4 -C - "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/3260a77d6f04ad2a5b227b1915b6a1d148140fad/$file" -o "$file"
    echo "$sha  $file" | sha256sum -c
done <q8.sha
