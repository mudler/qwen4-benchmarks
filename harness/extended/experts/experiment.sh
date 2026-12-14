set -eu
mkdir -p control
cp -a build/bin control/
for f in 0111-*patch 0112-*patch 0113-*patch;do patch -d src -p1 --batch -F0 < "$f";done
for f in 0112-*.diff 0113-*.diff; do patch -d src -p1 --batch -F0 < "$f"; done
bash build.sh
