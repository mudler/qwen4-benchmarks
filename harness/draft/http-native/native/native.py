"""Serve token IDs over GEN or BGEN. Write per-request metrics to stdout and raw events to stderr."""
import json
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter as clock


def event(proc):
    line = proc.stdout.readline()
    now = clock()
    if not line:
        raise RuntimeError(f"engine closed stdout, exit {proc.poll()}")
    print(now, line.rstrip(), file=sys.stderr)
    parts = line.split()
    if parts[:1] == ["ERR"]:
        raise RuntimeError(line.strip())
    return now, parts or [""]


def run(proc, rows, rep, meta):
    p = len(rows)
    n = len(rows[0])
    requests = []
    for k, ids in enumerate(rows):
        cmd = f"BGEN {k}" if p > 1 else "GEN"
        requests.append(f"{cmd} 128 temperature=0 seed=1 {','.join(map(str, ids))}\n")
    batch = "".join(requests)
    stamps = [[] for _ in rows]
    metrics = {}
    finished = {}
    pending = []
    start = clock()
    proc.stdin.write(batch)
    proc.stdin.flush()
    while len(finished) < p:
        now, parts = event(proc)
        kind = parts[0]
        if kind == "T":
            pending.append(now)
        elif kind == "BT":
            stamps[int(parts[1])].extend([now] * (len(parts) - 2))
        elif kind == "DONE":
            done = parts
            if p == 1:
                stamps[0] = pending
                metrics[0] = done
                finished[0] = int(done[1])
        elif kind == "BADM":
            k = int(parts[1])
            stamps[k].extend(pending)
            pending.clear()
            metrics[k] = done
            if parts[2] == "0":
                finished[k] = -1
        elif kind == "BDONE":
            finished[int(parts[1])] = int(parts[2])
    wall = now - start
    for k, times in enumerate(stamps):
        d = metrics[k]
        seen = int(d[2])
        fresh = int(d[14]) if len(d) >= 15 else seen - int(d[8])
        ms = float(d[3])
        count = len(times)
        step = (times[-1] - times[0]) / (count - 1) if count > 1 else None
        status = "ok"
        if finished[k] < 0:
            status = "failed"
        elif seen != n or fresh != n or count != finished[k]:
            status = "mismatch"
        elif count != 128:
            status = "short"
        print(json.dumps(dict(**meta, interface="native", prompt_tokens=n, concurrency=p, rep=rep,
                              request=k, status=status, input_tokens=seen, output_tokens=count,
                              ttft_ms=1000 * (times[0] - start) if count else None,
                              tpot_ms=1000 * step if step else None, decode_tps=1 / step if step else None,
                              prefill_tps=fresh * 1000 / ms if ms > 0 else None, wall_s=wall)), flush=True)


def main():
    args = sys.argv[1:]
    meta = dict(device=os.environ["DEVICE"], engine=os.environ["ENGINE"],
                weights=os.environ["WEIGHTS"], mode=os.environ["MODE"], context_tokens=32768, trial=1)
    p = int(os.environ.get("P", 1))
    traces = json.loads(Path(__file__).with_name("ids.json").read_text())
    print("ARGV", args, file=sys.stderr)
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1) as proc:
        try:
            while event(proc)[1][0] != "READY":
                pass
            lengths = [512, 4096, 16384] if p == 1 else [512]
            if p == 1 and os.getenv("REPEAT_512") == "1":
                lengths.append(512)
            for n in lengths:
                for rep in range(4):
                    rows = traces[f"pp{n}-p{p}-r{rep}"]
                    assert len(rows) == p
                    run(proc, rows, rep, meta)
        finally:
            if proc.poll() is None:
                proc.stdin.write("QUIT\n")
                proc.stdin.flush()
                proc.stdin.close()
            for line in proc.stdout:
                print(clock(), line.rstrip(), file=sys.stderr)
    sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
