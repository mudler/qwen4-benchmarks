"""Independently verify GGUF v3 payloads, shapes, non-target identities and new scale values."""
import csv
import hashlib
from math import prod, isfinite
from pathlib import Path
import struct
import sys

if not __debug__:
    raise RuntimeError("Run without -O")
BLOCKS = {0: (1, 4), 8: (32, 34), 13: (256, 176), 20: (32, 18), 30: (1, 2), 40: (64, 36)}


def directory(stream):
    def read(fmt):
        return struct.unpack("<"+fmt, stream.read(struct.calcsize("<"+fmt)))[0]
    def string():
        return stream.read(read("Q")).decode()
    def skip(t):
        if t == 8:
            stream.seek(read("Q"), 1)
        elif t == 9:
            child, length = read("I"), read("Q")
            for _ in range(length):
                skip(child)
        else:
            stream.seek([1, 1, 2, 2, 4, 4, 4, 1, None, None, 8, 8, 8][t], 1)
    assert stream.read(4) == b"GGUF" and read("I") == 3
    count, pairs = read("Q"), read("Q")
    align = 32
    for _ in range(pairs):
        key, t = string(), read("I")
        if key == "general.alignment":
            assert t == 4
            align = read("I")
        else:
            skip(t)
    entries = {}
    total = 0
    for _ in range(count):
        name = string()
        assert name not in entries
        shape = tuple(read("Q") for _ in range(read("I")))
        t, offset = read("I"), read("Q")
        block, size = BLOCKS[t]
        assert shape[0] % block == 0 and offset == total
        nbytes = prod(shape)//block*size
        entries[name] = t, shape, offset, nbytes
        total += (nbytes + align - 1)//align*align
    start = (stream.tell() + align - 1)//align*align
    return start, entries


def inspect(path):
    result = {}
    with open(path, "rb") as stream:
        start, entries = directory(stream)
        for name, (t, shape, offset, size) in entries.items():
            stream.seek(start+offset)
            if name.endswith(".ffn_down_exps.scale"):
                assert t == 0 and shape == (256,)
                values = struct.unpack("<256f", stream.read(1024))
                assert all(isfinite(x) and x > 0 for x in values)
                stream.seek(start+offset)
            h = hashlib.sha256()
            while size:
                data = stream.read(min(size, 16<<20))
                assert data
                h.update(data)
                size -= len(data)
            result[name] = t, shape, h.hexdigest()
        assert stream.tell() == Path(path).stat().st_size
    return result


before, after = map(inspect, sys.argv[1:3])
target = {f"blk.{i}.ffn_down_exps.weight" for i in range(40)}
added = {s[:-6]+"scale" for s in target}
assert target <= before.keys() and before.keys() <= after.keys()
assert after.keys()-before.keys() == added
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(["tensor","source_type","dest_type","shape","source_sha256","dest_sha256"])
for name in sorted(after):
    old_t, old_shape, old_hash = before.get(name, ("", (), ""))
    t, shape, digest = after[name]
    if name in target:
        assert old_t == 13 and t == 40 and shape == old_shape and old_hash != digest
    elif name not in added:
        assert before[name] == after[name]
    writer.writerow([name,old_t,t,"x".join(map(str,shape)),old_hash,digest])
print(f"Verified {len(target)} converted tensors, {len(added)} new scales, {len(before)-40} unchanged payloads", file=sys.stderr)
