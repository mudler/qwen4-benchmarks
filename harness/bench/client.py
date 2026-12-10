"""HTTP replay client: one cell, one rep, against an already started server (no retries).

Changes against a plain replay client: the server host, the request
body and the tokenizer come from the caller (see adapters.py); no workload manifest check here;
the final server `timings` object (draft counts) is kept in each record.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import math
import re
from pathlib import Path
import socket
import threading
from time import monotonic as clock

ROUTES = {'openai': '/v1/completions', 'ollama': '/api/generate'}


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf8')


class Request:
    def __init__(self, target, row, expected, directory, condition):
        self.api, self.host, self.port, self.cv = target['api'], target.get('host', '127.0.0.1'), target['port'], condition
        self.directory = directory / str(row['id'])
        self.directory.mkdir(parents=True)
        self.body = target['body_fn'](row)
        (self.directory / 'request.json').write_bytes(self.body)
        self.raw = bytearray()
        self.log = dict(id=row['id'], kind=row['kind'], t=row['t'], max_tokens=row['max_tokens'],
                        expected_input_tokens=expected, sent=None, terminal=None, http_status=None,
                        finish=None, done=False, error=None, deltas=[], usage=None, native={}, timings=None,
                        outcome='missing')

    def event(self, payload, now):
        r = self.log
        with self.cv:
            if self.api == 'openai' and payload == b'[DONE]':
                r['done'] = True
            else:
                obj = json.loads(payload)
                if obj.get('error') is not None or obj.get('object') == 'error':
                    raise ValueError(f'server error: {obj}')
                if self.api == 'ollama':
                    delta = obj.get('response', '')
                    if obj.get('done') is True:
                        r.update(done=True, finish=obj.get('done_reason'), native={
                            k: v for k, v in obj.items() if k.endswith(('_duration', '_count'))})
                else:
                    choices = obj['choices']
                    if len(choices) > 1:
                        raise ValueError('unexpected multiple choices')
                    ch = choices[0] if choices else {}
                    if ch.get('error') is not None:
                        raise ValueError(f'choice error: {ch}')
                    delta = ch.get('text', '')
                    if ch.get('finish_reason') is not None:
                        r['finish'] = ch['finish_reason']
                    if isinstance(obj.get('timings'), dict):
                        r['timings'] = obj['timings']
                    if obj.get('usage') is not None:
                        if not isinstance(obj["usage"], dict):
                            raise ValueError("invalid usage object")
                        r['usage'] = obj['usage']
                if r['finish'] is not None or r['done']:
                    r.setdefault('decode_end_at', now)
                if not isinstance(delta, str):
                    raise ValueError('non-text completion')
                if delta:
                    r['deltas'].append([now, delta])
            self.cv.notify_all()

    def consume(self, response):
        r = self.log
        if response.status != 200:
            while chunk := response.read1(65536):
                self.raw.extend(chunk)
            return
        fields = []
        for line in response:
            now = clock()
            self.raw.extend(line)
            value = line.rstrip(b'\r\n')
            if r['error']:
                continue  # drain trailing evidence after an in-band error
            try:
                if self.api == 'ollama':
                    if value.strip():
                        self.event(value, now)
                elif value.startswith(b'data:'):
                    fields.append(value[5:].lstrip(b' '))
                elif not value and fields:
                    self.event(b'\n'.join(fields), now)
                    fields.clear()
                elif value and not value.startswith((b':', b'event:', b'id:', b'retry:')):
                    raise ValueError('invalid SSE: ' + repr(value[:256]))
            except (ValueError, TypeError, AttributeError, KeyError) as exc:
                with self.cv:
                    r['error'] = repr(exc)
                    self.cv.notify_all()

    def send(self, timeout):
        r = self.log
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        sock = None
        def interrupt():
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        timer = threading.Timer(timeout, interrupt)
        r['sent'] = clock()
        deadline = r['sent'] + timeout
        try:
            timer.start()
            conn.connect()
            sock = conn.sock  # HTTPConnection relinquishes this on Connection: close
            if clock() >= deadline:
                raise TimeoutError('connect deadline')
            conn.request('POST', ROUTES[self.api], self.body, {'Content-Type': 'application/json',
                         'Connection': 'close', 'Accept-Encoding': 'identity'})
            with conn.getresponse() as response:
                r.update(http_status=response.status, headers=response.getheaders(), headers_at=clock())
                self.consume(response)
        except Exception as exc:
            r['error'] = repr(exc)
        finally:
            with self.cv:
                r['terminal'] = clock()
                text = ''.join(v for _, v in r['deltas'])
                if re.match(r'(?i)^\s*(?:error(?: processing request|:)|context exceeded|the request exceeds the available context)', text):
                    r['error'] = 'embedded error text'
                if r['terminal'] >= deadline or (r['error'] or '').startswith('TimeoutError('):
                    outcome = 'timeout'
                elif r['http_status'] not in (None, 200):
                    outcome = 'reject'
                elif not r['error'] and r['done'] and r['finish'] in ('stop', 'length') and text:
                    outcome = 'ok'
                else:
                    outcome = 'partial' if text else 'error'
                r['outcome'] = outcome
                self.cv.notify_all()
            timer.cancel()
            conn.close()

    def save(self, tokenizer):
        r = self.log
        (self.directory / 'response.raw').write_bytes(self.raw)
        deltas = r['deltas']
        text = ''.join(s for _, s in deltas)
        n = tokenizer.count(text)
        usage = r['usage'] or {}
        actual = usage.get('prompt_tokens')  # Ollama prompt_eval_count may exclude reused KV
        expected = r['expected_input_tokens']
        r.update(output_tokens=n, ttft_s=deltas[0][0]-r['sent'] if deltas else None,
                 elapsed_s=r['terminal']-r['sent'] if r['sent'] is not None else None,
                 interval_tpot_s=(deltas[-1][0]-deltas[0][0])/(n-1) if n > 1 else None,
                 serving_input_count='unverified' if actual is None else
                 ('match' if expected == actual else 'mismatch'))
        dump(self.directory / 'record.json', r)


class Phase:
    def __init__(self, requests):
        self.requests = requests
        self.gate = None
        self.cancelled = False

    def start(self, executor, timeout, serial=False):
        # Prepare a worker per arrival before setting the common phase clock.
        cv = self.requests[0].cv
        workers = 1 if serial else len(self.requests)
        ready = threading.Barrier(workers+1)
        def worker(batch):
            ready.wait()
            for req in batch:
                with cv:
                    cv.wait_for(lambda: self.gate is not None or self.cancelled)
                    if self.cancelled:
                        return
                    while (delay := self.gate + req.log['t'] - clock()) > 0:
                        cv.wait(delay)
                    req.log['offered_at'] = self.gate + req.log['t']
                req.send(timeout)
                if serial and req.log['outcome'] != 'ok':
                    break
        batches = [self.requests] if serial else [[req] for req in self.requests]
        futures = [executor.submit(worker, batch) for batch in batches]
        ready.wait()
        return futures

    def release(self):
        cv = self.requests[0].cv
        with cv:
            self.gate = clock()
            cv.notify_all()

    def summary(self):
        rows = [req.log for req in self.requests]
        ok = [r for r in rows if r['outcome'] == 'ok']
        counts = Counter(r['outcome'] for r in rows)
        last = max((r['terminal'] for r in rows if r['terminal'] is not None), default=None)
        wall = last-self.gate if last is not None else None
        tokens = sum(r['output_tokens'] for r in ok)
        return dict(expected=len(rows), attempted=len(rows)-counts['missing'], completed=len(ok),
                    outcomes=dict(counts), release=self.gate, last_terminal=last, wall_s=wall,
                    successful_output_tokens=tokens, successful_tokens_per_s=tokens/wall if wall and ok else None,
                    unfinished_output_tokens=sum(r['output_tokens'] for r in rows if r['outcome'] != 'ok'))


def execute(cell_name, phase_rows, target, tokenizer, out, rep, timeout=900, overlap=120, spec=None):
    """phase_rows: {'prime'|'incumbents'|'trace'|'probe': (rows, expected_input_counts)}. A warmup phase is added."""
    cv = threading.Condition()
    out.mkdir(parents=True, exist_ok=False)
    phases = {}
    for name in ('warmup', 'prime', 'incumbents', 'trace', 'probe'):
        if name == 'warmup':
            rows = [dict(id=0, kind='warmup', t=0, prompt='hello', max_tokens=8)]
            expected = [tokenizer.count('hello')]
        elif name in phase_rows:
            rows, expected = phase_rows[name]
        else:
            continue
        if not rows or len(expected) != len(rows):
            raise ValueError(f'{name}: missing rows or counts')
        requests = []
        for row, n in zip(rows, expected):
            if (type(row['id']) is not int or not math.isfinite(row['t']) or row['t'] < 0 or
                    type(row['max_tokens']) is not int or row['max_tokens'] < 1 or n != tokenizer.count(row['prompt'])):
                raise ValueError(f'{name}: invalid row or input count, id={row["id"]}')
            requests.append(Request(target, row, n, out/name, cv))
        phases[name] = Phase(requests)

    summary = dict(cell=cell_name, rep=rep, spec=spec, api=target['api'],
                   endpoint=f"http://{target.get('host', '127.0.0.1')}:{target['port']}{ROUTES[target['api']]}",
                   request_deadline_s=timeout, overlap_wait_s=overlap,
                   clock='monotonic seconds', invalid_reason=None, wall_start=None)
    import time as _time
    summary['wall_start'] = _time.time() - clock()    # wall time at monotonic zero, to match memory samples
    checks = []
    with ThreadPoolExecutor(sum(len(p.requests) for p in phases.values())) as pool:
        def run(name, serial=False):
            phase = phases[name]
            futures = phase.start(pool, timeout, serial)
            phase.release()
            for f in futures:
                f.result()
        for name in ('warmup', 'prime'):
            if name in phases:
                run(name, serial=True)
                if any(q.log['outcome'] != 'ok' for q in phases[name].requests):
                    summary['invalid_reason'] = name+' failed'
                    break
        if summary['invalid_reason'] is None:
            if 'incumbents' in phases:
                inc, newcomers = phases['incumbents'], phases['trace']
                checks.append('request-correlated simultaneous active decode/slots at release')
                inc_f = inc.start(pool, timeout)
                new_f = newcomers.start(pool, timeout)
                inc.release()
                with cv:
                    def ended():
                        return any(q.log['finish'] or q.log['done'] or q.log['error'] or q.log['terminal'] for q in inc.requests)
                    def decoded():
                        return all(q.log['deltas'] for q in inc.requests)
                    cv.wait_for(lambda: ended() or decoded(), max(0, inc.gate+overlap-clock()))
                    if not ended() and decoded() and clock() < inc.gate+overlap:
                        newcomers.release()
                    else:
                        summary['invalid_reason'] = 'incumbent overlap gate failed'
                        # Wake prepared newcomer workers without dispatching any arrivals.
                        newcomers.cancelled = True
                        cv.notify_all()
                for f in inc_f+new_f:
                    f.result()
            else:
                run('trace')
            if 'probe' in phases:
                run('probe')
    for p in phases.values():
        for q in p.requests:
            q.save(tokenizer)
    summary['phases'] = {k: p.summary() for k,p in phases.items()}
    if 'probe' in phases and phases['probe'].gate is not None:
        end = summary['phases']['trace']['last_terminal']
        summary['probe_recovery_s_from_drain'] = [q.log['terminal']-end if q.log['outcome']=='ok' else None
                                                   for q in phases['probe'].requests]
    dump(out/'summary.json', summary)
    return summary
