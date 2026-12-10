"""Memory sampler: wall clock samples of host memory in use, GPU memory in use (if reported) and one process RSS."""
import json
import subprocess
import threading
import time
from pathlib import Path


def read_meminfo():
    d = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        k, _, v = line.partition(':')
        d[k] = int(v.split()[0]) // 1024      # MiB
    return d


def gpu_used_mib():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=10).stdout.split()
        return int(out[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def rss_mib(pid):
    try:
        for line in Path(f'/proc/{pid}/status').read_text().splitlines():
            if line.startswith('VmRSS'):
                return int(line.split()[1]) // 1024
    except OSError:
        pass
    return None


def tree_rss_mib(pid):
    """RSS of a process and its children (servers that fork backends)."""
    total = rss_mib(pid) or 0
    try:
        for c in Path(f'/proc/{pid}/task/{pid}/children').read_text().split():
            total += tree_rss_mib(int(c))
    except OSError:
        pass
    return total


class Sampler(threading.Thread):
    def __init__(self, path, pid, interval=2.0):
        super().__init__(daemon=True)
        self.path, self.pid, self.interval = Path(path), pid, interval
        self.stop_event = threading.Event()

    def run(self):
        with self.path.open('a', buffering=1) as f:
            while not self.stop_event.is_set():
                m = read_meminfo()
                f.write(json.dumps(dict(t=time.time(), host_used_mib=m['MemTotal'] - m.get('MemAvailable', 0),
                                        gpu_used_mib=gpu_used_mib(), proc_rss_mib=tree_rss_mib(self.pid))) + '\n')
                self.stop_event.wait(self.interval)

    def stop(self):
        self.stop_event.set()
        self.join(timeout=10)


def peak(path, t0, t1):
    """Peak of each series between wall times t0 and t1 (inclusive)."""
    best = dict(host_used_mib=None, gpu_used_mib=None, proc_rss_mib=None, samples=0)
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return best
    for line in lines:
        s = json.loads(line)
        if t0 <= s['t'] <= t1:
            best['samples'] += 1
            for k in ('host_used_mib', 'gpu_used_mib', 'proc_rss_mib'):
                if s.get(k) is not None and (best[k] is None or s[k] > best[k]):
                    best[k] = s[k]
    return best
