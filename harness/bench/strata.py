"""Client for an engine with a native line protocol on stdin and stdout (token ids, no HTTP).

Protocol of the native engine (the engine is started with --serve):
  engine -> client:  INFO ...            settings line (spec=, batch_slots=, loop=)
                     READY <max_ctx> ... the engine accepts commands
                     PP <n_prompt> ...   prefill done
                     T <id>              one token (single stream, or the first token of a batch member)
                     BT <idx> <id>       one token of batch member idx
                     BADM <idx> <flag>   batch member admitted (flag 0 = refused)
                     BDONE <idx> <n>     batch member finished with n tokens
                     DONE <n_out> <n_prompt> <prefill_ms> <decode_tps> <finish> <accepted> <offered> ...
                     RESUME / ERR ...
  client -> engine:  GEN <cap> temperature=0 seed=1 <id,id,...>            single stream
                     BGEN <idx> <cap> temperature=0 seed=1 <id,id,...>     one line per batch member
Drafting is only active for a single GEN stream. The DONE line of engine 0.1.77 has no offered-draft count: the offered count is read from the SPEC line.
The run records every raw line in events.log.
"""
import json
import queue
import subprocess
import threading
import time
from time import monotonic as clock


class EngineError(RuntimeError):
    pass


class NativeSession:
    def __init__(self, argv, env, log_path, events_path, ready_timeout=900):
        self.events = open(events_path, 'a', buffering=1)
        self.err = open(log_path, 'ab')
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err,
                                     text=True, bufsize=1, env=env, start_new_session=True)
        self.q = queue.Queue()
        self.info = None
        threading.Thread(target=self._pump, daemon=True).start()
        deadline = clock() + ready_timeout
        try:
            while True:
                line = self._line(max(0.1, deadline - clock()))
                if line[0][:1] == ['INFO']:
                    self.info = line[0]
                if line[0][:1] == ['READY']:
                    self.ready = line[0]
                    break
        except BaseException:
            self.close()                 # never leave a half started engine behind
            raise

    def _pump(self):
        for s in self.proc.stdout:
            t = clock()
            self.events.write(f'{t:.6f} {s.rstrip()}\n')
            self.q.put((s.split(), t))
        self.q.put(None)

    def _line(self, timeout):
        try:
            item = self.q.get(timeout=timeout)
        except queue.Empty:
            raise EngineError('engine timeout')
        if item is None:
            raise EngineError('engine closed its output')
        if item[0][:1] == ['ERR']:
            raise EngineError(' '.join(item[0]))
        return item

    def run(self, rows, tokenizer, out_dir, rep, cap_timeout=900):
        """rows: trace rows (all released together). Returns the same summary shape as the HTTP client."""
        n = len(rows)
        batch = n > 1
        ids = [tokenizer.encode(r['prompt']) for r in rows]
        recs = [dict(id=r['id'], kind=r['kind'], t=0, max_tokens=r['max_tokens'], expected_input_tokens=len(i),
                     sent=None, terminal=None, http_status=None, finish=None, done=False, error=None, deltas=[],
                     usage=None, native={}, timings=None, outcome='missing') for r, i in zip(rows, ids)]
        hist = [[] for _ in rows]
        pending = []
        done = set()
        sent = clock()
        for k, (r, i) in enumerate(zip(rows, ids)):
            head = f'BGEN {k}' if batch else 'GEN'
            self.proc.stdin.write(f"{head} {r['max_tokens']} temperature=0 seed=1 {','.join(map(str, i))}\n")
            recs[k]['sent'] = sent
        self.proc.stdin.flush()
        dones = {}
        spec = {}
        deadline = sent + cap_timeout
        try:
            while len(done) < n:
                a, ts = self._line(max(0.1, deadline - clock()))
                if not a:
                    continue
                if a[0] == 'SPEC':
                    # harness fix 11: the DONE line of 0.1.77 carries accepted and emitted tokens, not offered drafts
                    # (offered drafts are mtp_drafted in the SPEC line). Keep the last SPEC line for the DONE that follows.
                    spec = dict(x.split('=', 1) for x in a[1:] if '=' in x)
                elif a[0] == 'DONE':
                    dones[len(dones)] = a
                    if not batch:
                        offered = int(spec.get('mtp_drafted', 0)) + int(spec.get('ext_drafted', 0)) if spec else int(a[7])
                        accepted = int(spec.get('mtp_accepted', 0)) + int(spec.get('ext_accepted', 0)) if spec else int(a[6])
                        recs[0].update(finish=a[5], done=True, native=dict(
                            n_out=int(a[1]), n_prompt=int(a[2]), prefill_ms=float(a[3]), decode_ms=float(a[4]),
                            accepted=accepted, offered=offered, raw_done=' '.join(a)),
                            timings=dict(draft_n=offered, draft_n_accepted=accepted))
                        spec = {}
                        done.add(0)
                elif a[0] == 'BT':
                    hist[int(a[1])].append((ts, int(a[2])))
                elif a[0] == 'T':
                    (pending if batch else hist[0]).append((ts, int(a[1])))
                elif a[0] == 'BADM':
                    k = int(a[1])
                    hist[k].extend(pending)
                    pending.clear()
                    if a[2] == '0':
                        recs[k]['error'] = 'admission refused'
                        done.add(k)
                elif a[0] == 'BDONE':
                    k = int(a[1])
                    recs[k].update(done=True, finish='length')
                    done.add(k)
        except EngineError as exc:
            for r in recs:
                r['error'] = r['error'] or repr(exc)
        end = clock()
        for k, r in enumerate(recs):
            r['terminal'] = end if r['terminal'] is None else r['terminal']
            r['deltas'] = [[t, f'<{i}>'] for t, i in hist[k]]
            ok = r['done'] and not r['error'] and len(hist[k]) > 0
            r['outcome'] = 'ok' if ok else ('partial' if hist[k] else 'error')
            if r['finish'] is None and ok:
                r['finish'] = 'length'
            r['output_tokens'] = len(hist[k])
            r['ttft_s'] = hist[k][0][0] - sent if hist[k] else None
            r['elapsed_s'] = r['terminal'] - sent
            r['interval_tpot_s'] = ((hist[k][-1][0] - hist[k][0][0]) / (len(hist[k]) - 1)) if len(hist[k]) > 1 else None
            r['serving_input_count'] = 'unverified'
            d = out_dir / 'trace' / str(r['id'])
            d.mkdir(parents=True)
            (d / 'record.json').write_text(json.dumps(r) + '\n')
        okrecs = [r for r in recs if r['outcome'] == 'ok']
        wall = end - sent
        tokens = sum(r['output_tokens'] for r in okrecs)
        summary = dict(cell=None, rep=rep, api='native', interface='native', invalid_reason=None, wall_start=time.time() - clock(),
                       phases=dict(trace=dict(expected=n, attempted=n, completed=len(okrecs),
                                              outcomes={o: sum(1 for r in recs if r['outcome'] == o) for o in {r['outcome'] for r in recs}},
                                              release=sent, last_terminal=end, wall_s=wall,
                                              successful_output_tokens=tokens,
                                              successful_tokens_per_s=tokens / wall if wall and okrecs else None,
                                              unfinished_output_tokens=sum(r['output_tokens'] for r in recs if r['outcome'] != 'ok'))))
        (out_dir / 'summary.json').write_text(json.dumps(summary) + '\n')
        return summary

    def warmup(self, tokenizer):
        rows = [dict(id=0, kind='warmup', t=0, prompt='hello', max_tokens=8)]
        import tempfile, pathlib
        with tempfile.TemporaryDirectory(dir=self.scratch if hasattr(self, 'scratch') else None) as d:
            s = self.run(rows, tokenizer, pathlib.Path(d), 0)
        return s['phases']['trace']['completed'] == 1

    def close(self):
        try:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=15)
        finally:
            self.events.close()
            self.err.close()
