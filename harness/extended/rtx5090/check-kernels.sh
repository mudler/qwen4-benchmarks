#!/usr/bin/env bash
set -eu
export TMPDIR="$PWD"
patch --batch -F0 -d src -p1 < patches/tests/0097*diff
bash exact.sh
bash index.sh
