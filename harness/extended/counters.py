"""Read Linux storage and swap counters for a server and its current children."""
from pathlib import Path


def snapshot(pid):
    """Use process parent IDs because a non-main thread can start the runner."""
    proc = Path("/proc")
    children = {}
    for entry in proc.iterdir():
        if entry.name.isdigit():
            try:
                raw = (entry / "stat").read_text()
                parent = int(raw[raw.rindex(")") + 2:].split()[1])
            except (OSError, ValueError, IndexError):
                continue
            children.setdefault(parent, []).append(int(entry.name))
    values = {}
    pending = [pid]
    while pending:
        process = pending.pop()
        if process in values:
            continue
        pending.extend(children.get(process, []))
        try:
            root = proc / str(process)
            storage = (root / "io").read_text().splitlines()
            status = (root / "status").read_text().splitlines()
            read = next(int(s.split()[1]) for s in storage if s.startswith("read_bytes:"))
            swap = next(int(s.split()[1]) for s in status if s.startswith("VmSwap:"))
        except (OSError, ValueError, StopIteration):
            continue
        values[process] = (read, swap)
    return values


def delta(before, after):
    """Avoid computing a delta across runner replacements."""
    if not before or before.keys() != after.keys():
        return {}
    read = sum(after[p][0] - before[p][0] for p in after)
    return dict(processes=len(after), read_bytes=read,
                swap_end_kib=sum(swap for _, swap in after.values()))


def export(root):
    """One row per burst. Absent process counters remain blank."""
    import json
    import re
    for path in sorted(root.rglob("pp*-p*-r*/result.json")):
        match = re.fullmatch(r"pp(\d+)-p(\d+)-r(\d+)", path.parent.name)
        if not match:
            continue
        data = json.loads(path.read_text())
        n, p, rep = map(int, match.groups())
        yield dict(prompt_tokens=n, concurrency=p, rep=rep,
                   processes=data.get("processes"), read_bytes=data.get("read_bytes"),
                   swap_end_kib=data.get("swap_end_kib"))


if __name__ == "__main__":
    import argparse
    import csv
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    rows = list(export(parser.parse_args().root))
    if not rows:
        parser.error("No request records")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
