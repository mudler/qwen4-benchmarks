set -eu
export TMPDIR="$PWD"
case $1 in
 trace) arms="mixed-off mixed-routes mixed-gather down-off down-routes down-gather down-bf16" ;;
 1) arms="mixed-clean mixed-off mixed-routes mixed-gather down-clean down-off down-routes down-gather down-bf16" ;;
 2) arms="down-routes down-gather down-bf16 down-clean down-off mixed-routes mixed-gather mixed-clean mixed-off" ;;
 3) arms="mixed-gather mixed-routes mixed-off mixed-clean down-bf16 down-gather down-routes down-off down-clean" ;;
 *) exit 2 ;;
esac
for arm in ${2:-$arms};do
  label=$1-$arm
  echo "$label $(date -u)"
  python3 guard.py "$label" bash time-one.sh "$arm" "$label"
done
