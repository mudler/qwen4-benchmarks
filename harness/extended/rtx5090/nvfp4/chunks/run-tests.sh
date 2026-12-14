set -eu
export TMPDIR="$PWD"
if [ "$#" -eq 0 ]; then
  set -- 1-2048 1-8192 1-16384 2-8192 2-16384 2-2048 3-16384 3-2048 3-8192
fi
for cell; do
  name=chunk-$cell
  batch=${cell##*-}
  echo "$name $(date -u)"
  python3 guard.py "$name" python3 chunk.py patched --name "$name" --lengths 16384 --batch "$batch"
done
