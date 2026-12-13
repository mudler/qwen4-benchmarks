"""Label HTTP data after verifying the model alias points to the NVFP4 GGUF."""
import hashlib
import json
import sys

with open("v2.gguf", "rb") as model:
    if hashlib.file_digest(model, "sha256").hexdigest() != (
        "d909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50"
    ):
        sys.exit("Unexpected GGUF")
for line in sys.stdin:
    row = json.loads(line)
    if row["mode"] != "ple-ram":
        sys.exit("Unexpected placement")
    row["weights"] = "NVFP4-GGUF"
    print(json.dumps(row))
