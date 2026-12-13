#!/usr/bin/env bash
set -eu
bench=${BENCH:-bench.py}
measure() {
    label=$1
    shift
    python "$bench" "$@" --name "switch-$label" --lengths 512 4096 16384 --rounds 6
}
measure baseline-a patched
measure order patched --switch MMQ_STREAM_K_ORDER
measure hc hc
measure baseline-b patched
measure inclusive-a patched --switch SMALL_K_INCLUSIVE
measure split patched --switch SMALL_K_INCLUSIVE --switch SPLIT_GATE
measure inclusive-b patched --switch SMALL_K_INCLUSIVE
measure pdl-off pdl-off
measure baseline-c patched
