"""List tensor type counts from the GGUF metadata without reading weights."""

import csv
import re
import struct
import sys
from collections import Counter


def read(fmt):
    return struct.unpack("<" + fmt, src.read(struct.calcsize("<" + fmt)))[0]


def string():
    return src.read(read("Q")).decode()


def skip(kind):
    if kind == 8:
        src.seek(read("Q"), 1)
    elif kind == 9:
        item_type, count = read("I"), read("Q")
        for _ in range(count):
            skip(item_type)
    else:
        src.seek([1, 1, 2, 2, 4, 4, 4, 1, None, None, 8, 8, 8][kind], 1)


with open(sys.argv[1], "rb") as src:
    if src.read(4) != b"GGUF" or read("I") != 3:
        raise ValueError("Expected GGUF version 3")
    n, m = read("Q"), read("Q")
    for _ in range(m):
        string()
        skip(read("I"))
    tensors = Counter()
    for _ in range(n):
        name = re.sub(r"^blk\.\d+\.", "blk.*.", string())
        src.seek(8 * read("I"), 1)
        tensors[name, read("I")] += 1
        read("Q")

types = {0: "F32", 1: "F16", 8: "Q8_0", 13: "Q5_K", 14: "Q6_K", 20: "IQ4_NL",
         30: "BF16", 40: "NVFP4"}
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(["tensor", "type_id", "type", "count"])
for (name, kind), count in sorted(tensors.items()):
    writer.writerow([name, kind, types.get(kind), count])
