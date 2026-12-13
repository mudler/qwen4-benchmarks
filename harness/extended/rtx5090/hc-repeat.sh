#!/usr/bin/env bash
set -eu
bench=${BENCH:-bench.py}
# Alternate the order within each pair of fresh server processes.
for run in 1-off 1-on 2-on 2-off 3-off 3-on 4-on 4-off; do
    arm=patched
    if [[ $run == *-on ]];then arm=hc; fi
    python "$bench" "$arm" --name "hc-repeat-$run" --lengths 4096 16384
done
