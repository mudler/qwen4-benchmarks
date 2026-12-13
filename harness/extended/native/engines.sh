set -eu
fetchengine(){
 curl -fsSL --retry 4 "$1" -o "$2.tar.gz"
 echo "$3  $2.tar.gz" | sha256sum -c -
 mkdir -p "$2"; tar -C "$2" -xzf "$2.tar.gz"; ls "$2"
}
fetchengine https://github.com/simplexai-labs/PolyStrata/releases/download/v0.2.20-poly.14/strata-poly-linux-x64-cuda13-dc9e3897afb92939.tar.gz poly 3d8970bbb24589f7aa4ccb9168838d4d69ca5bb6ba63e01b29727dda4aebc7dc 122324007
fetchengine https://github.com/jesdga95/basalt/releases/download/v0.7.3/basalt-v0.7.3-linux-x64.tar.gz basalt 800395a6520157e02096d9397548e8da0f492077e13b4c8fbc409659132852a3 84640150
fetchengine https://github.com/Niko1221/Strata/releases/download/v0.2.29/strata-q4-lite-0.1.77-linux-x86_64-cuda-cuda13.tar.gz strata d158125045a892f4e403f633b00c272c32ff5de99dbc5c36f4581b9a098c7c41 717974995
