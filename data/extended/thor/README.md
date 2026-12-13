# NVIDIA Thor run settings

The CPU and GPU share memory on this device. Both servers use SM 110 and CUDA 13.0.
These tests use the [same stock and patched sources, LocalAI frontend and GGUF files as GB10](../gb10/README.md).
The compiled binaries differ from the GB10 builds, which target SM 121a.
Across the three GGUF files, the LocalAI API and stock llama.cpp returned identical text on two of 27 measured single-stream requests.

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

A separate verbose stock launch at one slot reported 42 of 42 layers on the GPU, a CUDA model buffer of 24,042.35 MiB, flash attention and a microbatch of 2,048.
The diagnostic ran after the measurements.

Ollama 0.40.21 used the [GB10 Arm64 binary](../gb10/README.md#ollama).
It reported 42 of 42 layers on the GPU, separate KV caches with 32,768 tokens per stream and a batch and microbatch of 2,048.
All prompts reported zero cache hits. The 16,384-token requests used a fresh process.
At 4,096 tokens, the second measured response repeated a numeric filename pattern.
The same prompt caused a loop on GB10, although the full text hashes differ.
Ollama on both devices reported 128 generated tokens for the response and each stream contained 128 nonempty pieces.
Retokenizing the complete text returned 127 tokens in both cases.
The report excludes rates for that scenario.

## Q8_0

We used [the same two shards as GB10](../gb10/README.md#q8_0).
A separate single-slot stock launch before the measurements confirmed 42 of 42 layers on the GPU, a CUDA model buffer of 35,063.03 MiB, flash attention and a microbatch of 2,048.

LocalAI ran first. Its logs reported 41 GPU layers and zero expert layers on the CPU for every slot count.
Both servers shared a 32,768-token KV pool across slots. The LocalAI backend confirmed full prompt counts and 128 generated tokens for every request.
The response hashes matched on one of nine single-stream prompts, two of 12 at four streams and two of 24 at eight.

Ollama offloaded 42 of 42 layers. It used a batch and microbatch of 2,048 and separate 32,768-token KV caches.
All 60 requests reported zero cache hits and 128 generated tokens. The 16,384-token case used a fresh process.

## Mixed NVFP4 GGUF

The [model file and hash](../gb10/README.md#mixed-nvfp4-gguf) match the GB10 runs.
A separate single-slot stock launch before the measurements reported 41 of 41 layers on the GPU, a CUDA model buffer of 20,829.69 MiB, flash attention and a microbatch of 2,048.

Stock llama.cpp ran first. Both servers shared a 32,768-token KV pool across slots.
LocalAI reported 41 GPU layers and zero expert layers on the CPU for every slot count.
The backend logs confirmed full prompt counts and 128 generated tokens for all 60 requests, including warmups.
The LocalAI and stock response hashes matched on zero of nine single-stream prompts, one of 12 at four streams and one of 24 at eight.

Ollama offloaded 41 of 41 layers. Its model buffers used 20,829.69 MiB on CUDA and 10,986.57 MiB on the CPU.
All four processes confirmed flash attention, a batch and microbatch of 2,048 and separate 32,768-token KV caches.
The 16,384-token case used a fresh process. All 60 requests reported zero cache hits and 128 generated tokens.
