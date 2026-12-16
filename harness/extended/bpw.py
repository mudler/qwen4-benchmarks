"""Print parameters, bytes and bits per weight (BPW) from GGUF headers.

Usage: python3 bpw.py FILE [FILE ...]   (pass all shards of one model)
Reads only the header. Bytes per block come from ggml-common.h.
"""

import struct
import sys
from collections import defaultdict

# type id: (name, weights per block, bytes per block)
TYPES = {0: ("F32", 1, 4), 1: ("F16", 1, 2), 8: ("Q8_0", 32, 34),
         13: ("Q5_K", 256, 176), 14: ("Q6_K", 256, 210),
         20: ("IQ4_NL", 32, 18), 30: ("BF16", 1, 2), 40: ("NVFP4", 64, 36)}


def header(path):
    with open(path, "rb") as src:
        def read(fmt):
            return struct.unpack("<" + fmt, src.read(struct.calcsize("<" + fmt)))[0]

        def string():
            return src.read(read("Q")).decode()

        def skip(kind):
            if kind == 8:
                src.seek(read("Q"), 1)
            elif kind == 9:
                item, count = read("I"), read("Q")
                for _ in range(count):
                    skip(item)
            else:
                src.seek([1, 1, 2, 2, 4, 4, 4, 1, 0, 0, 8, 8, 8][kind], 1)

        if src.read(4) != b"GGUF" or read("I") != 3:
            raise ValueError("Expected GGUF version 3")
        n, m = read("Q"), read("Q")
        for _ in range(m):
            string()
            skip(read("I"))
        for _ in range(n):
            name = string()
            dims = [read("Q") for _ in range(read("I"))]
            kind = read("I")
            read("Q")
            yield name, dims, kind


total = defaultdict(lambda: [0, 0])
for path in sys.argv[1:]:
    for name, dims, kind in header(path):
        count = 1
        for d in dims:
            count *= d
        label, block, size = TYPES[kind]
        total[label][0] += count
        total[label][1] += count // block * size
params = sum(v[0] for v in total.values())
size = sum(v[1] for v in total.values())
for label, (count, nbytes) in sorted(total.items(), key=lambda kv: -kv[1][1]):
    print(f"{label:7} {count:>15,} weights {nbytes:>15,} bytes {8 * nbytes / count:6.3f} BPW")
print(f"total   {params:>15,} weights {size:>15,} bytes {8 * size / params:6.3f} BPW")
