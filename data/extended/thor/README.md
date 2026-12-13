# NVIDIA Thor run settings

The CPU and GPU share memory on this device. Both servers use SM 110 and CUDA 13.0.
These tests use the [same stock and patched sources, LocalAI frontend and GGUF files as GB10](../gb10/README.md).
The compiled binaries differ from the GB10 builds, which target SM 121a.

## Build and replay

Use an Arm64 environment with CUDA 13.0 on the compiler path, CMake 3.28.3, Ninja and the JPEG and zlib development headers.
We used the distribution packages for gRPC 1.51.1 and Protobuf 3.21.12, including the C++ plugin and protoc.
The [build script](../../../harness/extended/unified/build-thor.sh) applies the 44 LocalAI patches to a copy of the stock source.
It uses the CMake FindProtobuf module to locate the distribution package.
Our build used a compiler cache and source archives, so the binaries omit Git metadata.

```sh
bash harness/extended/unified/build-thor.sh thor-build
export GRPC_SERVER="$PWD/thor-build/build-lai/bin/grpc-server"
export PATH="$PWD/thor-build/build-stock/bin:$PATH"
```

Set `LOCALAI` to the Arm64 frontend and follow the [replay commands](../../../harness/extended/README.md#replay-a-server).
Check the filenames and model hashes before running. The executable hashes below identify the measured builds.
They can change with build paths and compiler versions.

| Executable | SHA-256 |
|---|---|
| stock llama-server | `7b1073e832db6e5d5cbbea02f4bf07b1200932c5d81949a3f91fa45db96cdea3` |
| LocalAI backend | `0e91df39a4c3b85bb862f99166b4609433927943e7c45aeba745a3bee659ab8f` |
| LocalAI frontend | `9cf77283a9cfa00a61232c5cd521a1e21ee26eec8884d44c35462103801eff75` |

## APEX I-Balanced v2

Stock llama.cpp ran first. Both servers reported one, four and eight slots with a shared KV pool of 32,768 tokens.
The launch requested flash attention for stock and automatic selection for LocalAI.
LocalAI reported 41 GPU layers and zero expert layers on the CPU for every slot count.

The LocalAI timing logs confirm all input token counts and 128 generated tokens for each request.
The API omitted cache counts. The model configuration disabled prompt reuse.
The default stock logs omit the effective microbatch size.
Only one of nine single-stream outputs matched across the two servers.
None of 12 matched at four streams, and two of 24 matched at eight.
