"""Measure contention while a single benchmark process tree runs on Linux."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def gpu_jobs():
    pids = subprocess.check_output(
        ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"],
        text=True,
    )
    return {int(line) for line in pids.splitlines() if line.strip()}


def other_cpu(group):
    samples = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text().rsplit(")", 1)[1].split()
        except (ProcessLookupError, FileNotFoundError, PermissionError):
            continue
        samples[int(stat.parent.name)] = fields
    own = {group}
    while True:
        added = {pid for pid, row in samples.items() if int(row[1]) in own} - own
        if not added:
            break
        own.update(added)
    ticks = {
        (pid, row[19]): int(row[11]) + int(row[12])
        for pid, row in samples.items()
        # PF_KTHREAD includes kernel workers that reclaim memory during model loading.
        if pid not in own and not (int(row[6]) & 0x00200000)
    }
    return time.monotonic(), ticks, own


def main():
    name = sys.argv[1]
    if gpu_jobs():
        sys.exit("GPU busy")
    hz = os.sysconf("SC_CLK_TCK")
    prev, ticks, _ = other_cpu(None)
    child = subprocess.Popen(sys.argv[2:], start_new_session=True)
    peak = 0
    peak_cpu = 0
    with open(name + "-cpu.log", "w") as log:
        while True:
            print(time.time(), file=log)
            print(Path("/proc/stat").read_text().splitlines()[0], file=log, flush=True)
            jobs = gpu_jobs()
            now, current, own = other_cpu(child.pid)
            foreign = sum(Path(f"/proc/{pid}").exists() for pid in jobs - own)
            if foreign and not peak and child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            peak = max(peak, foreign)
            busy = sum(current[k] - ticks[k] for k in current.keys() & ticks.keys())
            peak_cpu = max(peak_cpu, busy / hz / (now - prev))
            prev, ticks = now, current
            if child.poll() is not None:
                break
            time.sleep(0.5)
    result = dict(name=name, exit_status=child.returncode,
                  peak_other_gpu_processes=peak, peak_other_cpu_cores=round(peak_cpu, 3))
    Path(name + "-guard.json").write_text(json.dumps(result) + "\n")
    print(result, file=sys.stderr, flush=True)
    if child.returncode or peak or peak_cpu >= 1:
        sys.exit("Interference or failed run. Inspect logs and repeat separately.")


if __name__ == "__main__":
    main()
