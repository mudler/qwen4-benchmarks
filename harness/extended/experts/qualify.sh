#!/usr/bin/env bash
# Continue after the mixed expert trials. Use the same binary directories and prompts.
set -eu
export TMPDIR="$PWD"
case "$1" in
  4) arms="mixed-off mixed-clean mixed-gather"; slots=1 ;;
  5) arms="mixed-gather mixed-off mixed-clean"; slots=1 ;;
  6) arms="mixed-clean mixed-gather mixed-off"; slots=1 ;;
  p4) arms="mixed-clean mixed-off mixed-gather"; slots=4 ;;
  p8) arms="mixed-gather mixed-off mixed-clean"; slots=8 ;;
  *) exit 2 ;;
esac
for arm in $arms;do
(
  source arm.sh "$arm"
  label="$1-$arm"
  echo "$label $(date -u)"
  if [[ $slots = 1 ]];then
    python3 guard.py "$label" bash time-one.sh "$arm" "$label"
  else
    python3 guard.py "$label" python3 runner.py patched --model "$MODEL" --name "$label" \
      --slots "$slots" --lengths 512 --port 19397
  fi
)
done
