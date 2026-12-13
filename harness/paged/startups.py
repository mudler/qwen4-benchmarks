"""Publish startup evidence from the original server logs without paths or identifiers."""
import argparse
import json
from pathlib import Path
import re

from audit import export


def inspect(directory):
    records = []
    for path in sorted(directory.glob("servers/*/*/server.log")):
        # Keep the startup section. Debug logs later contain every response fragment.
        with path.open("rb") as file:
            log = file.read(4 * 1024 * 1024).decode(errors="replace")
        arm = path.parent.parent.name
        first = path.parent.name.rsplit("-", 1)[0]
        if "cudaMalloc failed: out of memory" in log:
            status = "out of memory"
        elif (path.parent / "startup.json").exists():
            status = "started"
        else:
            raise ValueError(f"Unknown startup outcome for {arm} {first}")

        def field(regex):
            match = re.search(regex, log)
            if not match:
                raise ValueError(f"No {regex} for {arm} {first}")
            return match[1]

        record = dict(arm=arm, first_case=first, status=status,
                      slots=field(r"n_seq_max\s*=\s*(\d+)"),
                      allocated=field(r"n_ctx\s*=\s*(\d+)"),
                      batch=field(r"n_batch\s*=\s*(\d+)"),
                      microbatch=field(r"n_ubatch\s*=\s*(\d+)"),
                      layers=field(r"offloaded (\d+/\d+) layers"),
                      cuda_weights_mib=field(r"CUDA0 model buffer size =\s*([\d.]+) MiB"),
                      unified=field(r"kv_unified\s*=\s*'?(true|false)"),
                      paging=field(r"paged serving: (on|off),") if arm != "stock" else "",
                      budget=field(r"prefill budget=(-?\d+)") if arm != "stock" else "",
                      compute_mib=field(r"CUDA0 compute buffer size =\s*([\d.]+) MiB")
                      if status == "started" else field(r"allocating ([\d.]+) MiB on device"))
        if status == "started":
            verified = json.loads((path.parent / "startup.json").read_text())
            for key, raw in [("slots", "slots"), ("allocated", "allocated"), ("batch", "n_batch"),
                             ("microbatch", "n_ubatch")]:
                if int(record[key]) != verified[raw]:
                    raise ValueError(f"Mismatch in {key}")
        records.append(record)
    return records


def repeat_checks(directory):
    for path in sorted(directory.glob("r[12]/servers/*/*/startup.json")):
        yield dict(rep=path.relative_to(directory).parts[0][1:],
                   first_case=path.parent.name.rsplit("-", 1)[0],
                   **json.loads(path.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--repeats", action="store_true", help="Read verified startup records under r1 and r2")
    args = parser.parse_args()
    export(repeat_checks(args.raw) if args.repeats else inspect(args.raw), args.csv)
