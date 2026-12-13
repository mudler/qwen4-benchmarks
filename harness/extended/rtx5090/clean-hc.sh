#!/usr/bin/env bash
set -eu
while true; do date +%s.%N;head -1 /proc/stat;sleep 0.25;done > hc-cpu.log &
sampler=$!
trap 'kill "$sampler"' EXIT
bash hc-repeat.sh
