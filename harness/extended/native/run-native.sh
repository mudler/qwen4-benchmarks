set -eu
base=$(dirname "$0")
mkdir -p "$OUT"
for P in 1 4 8; do
 export P
 flags=()
 if [ "$P" != 1 ]; then
  if [ "$ENGINE" = basalt ]; then flags+=(--max-running "$P"); else flags+=(--batch "$P"); fi
 fi
 echo "Starting $DEVICE $ENGINE P$P"
 timeout 480 python3 "$base"/native.py "$@" "${flags[@]}" >"$OUT"/p"$P".jsonl 2>"$OUT"/p"$P".log || { tail -12 "$OUT"/p"$P".log; test "$P" != 1 || exit 3; }
 tail -2 "$OUT"/p"$P".jsonl
done
