set -eu
mkdir -p checks
for arm in mixed-clean mixed-off;do
(
  source arm.sh "$arm"
  exe="$EXE/bin/llama-server"
  ldd "$exe" >checks/$arm.ldd
  if grep -F 'not found' checks/$arm.ldd;then exit 1;fi
  grep 'libggml-cuda.so' checks/$arm.ldd |grep -Fq "$PWD/$EXE/bin/"
  awk '/lib(ggml|llama|mtmd).*=>/{print $3}' checks/$arm.ldd |while read -r lib;do
    case "$(realpath "$lib")" in "$PWD/$EXE/bin/"*) ;; *) exit 1;;esac
    sha256sum "$lib" |sed -E 's#  .*/#  #'
  done >checks/$arm.sha
  sha256sum "$exe" >>checks/$arm.sha
)
done
