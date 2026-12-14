"""Cross-check native events against metrics before adding output hashes."""
import hashlib
from itertools import groupby
import re
import json
from pathlib import Path
import sys



def anomaly(ids, text):
    longest, token = max((len(list(group)), key) for key, group in groupby(ids))
    if longest >= 32:
        return f"{longest} consecutive occurrences of token {token}"
    if re.search(r"(.)\1{31}", text, flags=re.DOTALL):
        return "At least 32 identical consecutive characters"
    for width in range(2, 17):
        for start in range(0, len(ids) - 48 + 1):
            segment = ids[start:start + 48]
            if segment[width:] == segment[:-width]:
                return f"A {width}-token pattern repeats across 48 tokens"
    return None


def validate(path, tokenizer):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    guard = json.loads(path.with_name(path.stem + "-guard.json").read_text())
    assert guard["exit_status"] == guard["peak_other_gpu_processes"] == 0
    assert guard["peak_other_cpu_cores"] < 1
    p = rows[0]["concurrency"]
    assert len(rows) in ((12, 16) if p == 1 else (4 * p,))
    first, active = [], {}
    done = {}
    seen = 0
    for line in path.with_suffix(".log").read_text().splitlines():
        match = re.search(r"\d+\.\d+ (?:T|BT|DONE|BADM|BDONE) .*", line)
        if not match:
            continue
        bits = match.group().split()
        if len(bits) < 3 or not bits[0].replace(".", "").isnumeric():
            continue
        _, event, *args = bits
        if event == "T":
            first.append(int(args[0]))
        elif event == "DONE":
            timing = args
            if p == 1:
                done[0] = (first, timing, 0, 0)
                first = []
        elif event == "BADM":
            k = int(args[0])
            assert len(first) == int(timing[0]) and args[1] in ("1", "2")
            if args[1] == "2":
                assert not first
            active[k] = (first, timing)
            first = []
        elif event == "BT":
            active[int(args[0])][0].append(int(args[1]))
        elif event == "BDONE":
            k = int(args[0])
            ids, timing = active.pop(k)
            assert k not in done and len(ids) == int(args[1])
            accepted = offered = 0
            if rows[0]["engine"] == "basalt":
                accepted, offered = map(int,args[4:6])
            elif rows[0]["engine"] == "polystrata":
                for arg in args[4:]:
                    if arg.startswith("drafts="):
                        offered, accepted = map(int, arg[7:].split(":"))
            done[k] = (ids, timing, accepted, offered)
        if len(done) == p:
            for k in range(p):
                row = rows[seen]
                ids, timing, accepted, offered = done[k]
                row["guard_cpu_peak"] = guard["peak_other_cpu_cores"]
                row["guard_gpu_peak"] = guard["peak_other_gpu_processes"]
                row["accepted"] = int(timing[5]) + accepted
                row["drafted"] = int(timing[6]) + offered
                assert 0 <= row["accepted"] <= row["drafted"]
                if row["mode"] == "off":
                    assert row["drafted"] == 0, "Unexpected drafting"
                elif row["drafted"] == 0:
                    row["status"] = "inactive"
                if p == 1:
                    assert len(ids) == int(timing[0])
                assert row["request"] == k and len(ids) == row["output_tokens"]
                assert row["concurrency"] == p and row["rep"] == (seen // p) % 4
                assert row["prompt_tokens"] == ([512,4096,16384][seen // 4] if p == 1 else 512)
                assert row["input_tokens"] == int(timing[1])
                n = int(timing[13]) if len(timing) >= 14 else int(timing[1]) - int(timing[7])
                row["cached_tokens"] = row["input_tokens"] - n
                assert abs(n * 1000 / float(timing[2]) - row["prefill_tps"]) < 1e-6
                text = tokenizer.decode(ids, skip_special_tokens=False)
                row["output_sha256"] = hashlib.sha256(text.encode()).hexdigest()
                reason = anomaly(ids, text)
                if reason:
                    row["status"] = "degenerate"
                    row["anomaly"] = reason
                print(json.dumps(row))
                seen += 1
            done.clear()
    assert seen == len(rows) and not first and not active and not done


if __name__ == "__main__":
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(sys.argv[1])
    for filename in sys.argv[2:]:
        validate(Path(filename), tokenizer)
