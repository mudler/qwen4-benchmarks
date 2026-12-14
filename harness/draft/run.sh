set -eu
export TMPDIR="$PWD"
for exe in build native;do
(
  export LD_LIBRARY_PATH="$PWD/$exe/bin:${LD_LIBRARY_PATH:-}"
  ldd "$exe/bin/llama-server" >"$exe.ldd"
  if grep 'not found' "$exe.ldd";then exit 1;fi
  grep 'libggml-cuda.so' "$exe.ldd" |grep -Fq "$PWD/$exe/bin/"
  sha256sum "$exe"/bin/{llama-server,*.so}
)
done >env.sha
for trial in 1 2 3;do
  arms="patched-off patched-mtp stock-mtp stock-off"
  if [ "$trial" = 2 ];then arms="stock-off stock-mtp patched-mtp patched-off";fi
  if [ "$trial" = 3 ];then arms="patched-mtp patched-off stock-off stock-mtp";fi
  for arm in $arms;do
   (
    name=$trial-$arm
    exe=build
    [[ $arm = stock-* ]] && exe=native
    export DRAFT=${arm##*-} LD_LIBRARY_PATH="$PWD/$exe/bin:${LD_LIBRARY_PATH:-}"
    echo "$name $(date -u)"
    python3 guard.py "$name" python3 runner.py "${arm%-*}" --name "$name" --port 19397
   ) || { echo "Failed $trial-$arm";exit 1; }
  done
done
echo Done
