set -eu
mkdir -p runs
export TMPDIR="$PWD"
if [ "$#" -eq 0 ]; then
  set -- 1-flat 1-grouped 1-mmq 1-chunks 2-grouped 2-chunks 2-flat 2-mmq 3-mmq 3-flat 3-chunks 3-grouped 4-chunks 4-mmq 4-grouped 4-flat
fi
for label; do
  test ! -f "runs/$label.log"
  echo "$label $(date -u)"
  python3 guard.py "runs/$label" timeout 360 bash arm.sh "$label"
done
