#!/usr/bin/env python3
"""Fake engines for tests: stock-like, LocalAI-like, Ollama-like (HTTP) and a native line protocol engine.

  mock_engines.py stock|localai|ollama|strata [engine flags...]

Behaviour switches (environment): MOCK_MAX_SLOTS (exit 1 above it), MOCK_FAIL_START=1,
MOCK_DIVERGE=1 (output differs once drafting is on), MOCK_TOKEN_MS (decode time per token),
MOCK_EARLY_STOP=1 (stop 3 tokens early when ignore_eos is not set).
"""
import hashlib
import http.server
import json
import os
import re
import signal
import socketserver
import sys
import threading
import time
from pathlib import Path

TOKEN_MS = float(os.environ.get('MOCK_TOKEN_MS', '2'))


def err(msg):
    sys.stderr.write(msg + '\n')
    sys.stderr.flush()


def words_of(prompt):
    return prompt.split()


def gen_tokens(prompt, n, spec_on):
    h = int(hashlib.md5(prompt.encode()).hexdigest()[:8], 16)
    toks = [f'w{(h + i * 7) % 997}' for i in range(n)]
    if spec_on and os.environ.get('MOCK_DIVERGE') == '1' and n > 5:
        toks[5] = 'zz'
    return toks


class State:
    kind = 'stock'
    slots = 1
    ctx = 0
    spec = False
    model = 'm'
    lock = threading.Lock()


def sse(h, obj):
    h.wfile.write(b'data: ' + json.dumps(obj).encode() + b'\n\n')
    h.wfile.flush()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def log_message(self, *a):
        pass

    def reply(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ('/health', '/readyz', '/api/version', '/v1/models'):
            self.reply(200, {'status': 'ok', 'version': 'mock'})
        elif self.path == '/slots':
            self.reply(200, [{'id': i, 'n_ctx': State.ctx} for i in range(State.slots)])
        else:
            self.reply(404, {})

    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(n) or b'{}')
        if self.path == '/tokenize':
            return self.reply(200, {'tokens': list(range(len(words_of(body.get('content', '')))))})
        if self.path == '/v1/completions':
            return self.completions(body)
        if self.path == '/api/generate':
            return self.generate(body)
        self.reply(404, {})

    def prefill_sleep(self, prompt):
        time.sleep(len(words_of(prompt)) * 0.00002)

    def completions(self, body):
        prompt, cap = body['prompt'], body['max_tokens']
        if len(words_of(prompt)) + cap > State.ctx:
            return self.reply(400, {'error': {'message': 'the request exceeds the available context size'}})
        stop = cap if body.get('ignore_eos') else max(1, cap - 3 if os.environ.get('MOCK_EARLY_STOP') == '1' else cap)
        toks = gen_tokens(prompt, stop, State.spec)
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        t0 = time.monotonic()
        self.prefill_sleep(prompt)
        pre_ms = (time.monotonic() - t0) * 1000
        step = 3 if State.spec else 1
        i = 0
        drafted = accepted = 0
        while i < len(toks):
            chunk = toks[i:i + step]
            time.sleep(TOKEN_MS / 1000)
            i += len(chunk)
            if State.spec:
                drafted += 2
                accepted += len(chunk) - 1
            sse(self, {'choices': [{'text': ''.join(' ' + t for t in chunk), 'finish_reason': None}]})
        timings = {'prompt_n': len(words_of(prompt)), 'prompt_ms': pre_ms, 'predicted_n': len(toks)}
        if State.spec:
            timings.update(draft_n=drafted, draft_n_accepted=accepted)
        sse(self, {'choices': [{'text': '', 'finish_reason': 'length' if stop == cap else 'stop'}], 'timings': timings})
        sse(self, {'choices': [], 'usage': {'prompt_tokens': len(words_of(prompt)), 'completion_tokens': len(toks)}})
        self.wfile.write(b'data: [DONE]\n\n')
        err(f'prompt eval time = {pre_ms:.2f} ms / {len(words_of(prompt))} tokens ( 0.1 ms per token, 10 tokens per second)')
        if State.spec:
            err(f'draft acceptance rate = 0.5 ({accepted} accepted / {drafted} generated)')

    def generate(self, body):
        prompt, o = body['prompt'], body.get('options', {})
        cap = o.get('num_predict', 16)
        draft = o.get('draft_num_predict', 0)
        toks = gen_tokens(prompt, cap, draft > 0)
        self.send_response(200)
        self.send_header('Content-Type', 'application/x-ndjson')
        self.end_headers()
        self.prefill_sleep(prompt)
        step = 3 if draft else 1
        i = 0
        while i < len(toks):
            chunk = toks[i:i + step]
            i += len(chunk)
            time.sleep(TOKEN_MS / 1000)
            self.wfile.write(json.dumps({'response': ''.join(' ' + t for t in chunk), 'done': False}).encode() + b'\n')
            self.wfile.flush()
        self.wfile.write(json.dumps({'response': '', 'done': True, 'done_reason': 'length', 'eval_count': len(toks),
                                     'prompt_eval_count': len(words_of(prompt))}).encode() + b'\n')
        if draft:
            err(f'--spec-type draft-mtp {len(toks) // 2} accepted / {len(toks)} generated')


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(port):
    srv = Server(('127.0.0.1', port), Handler)
    srv.serve_forever()


def flag(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def check_start(slots):
    if os.environ.get('MOCK_FAIL_START') == '1':
        err('mock: failing on purpose')
        sys.exit(1)
    mx = os.environ.get('MOCK_MAX_SLOTS')
    if mx and slots > int(mx):
        err(f'mock: out of memory with {slots} slots')
        sys.exit(1)


def run_stock(argv):
    State.slots, State.ctx = int(flag(argv, '-np', 1)), int(flag(argv, '-c', 0))
    State.spec = '--spec-type' in argv
    check_start(State.slots)
    err(f'llama_context: n_ctx         = {State.ctx}')
    err('llama_context: n_batch       = %s' % flag(argv, '-b', 2048))
    err(f"srv init: initializing, n_slots = {State.slots}, n_ctx_slot = {State.ctx}, kv_unified = 'true'")
    err('offloaded 42/42 layers to GPU')
    if State.spec:
        err('--spec-type ' + flag(argv, '--spec-type'))
    serve(int(flag(argv, '--port')))


def run_localai(argv):
    models = Path(flag(argv, '--models-path'))
    yaml = (models / 'm.yaml').read_text()
    State.ctx = int(re.search(r'context_size:\s*(\d+)', yaml)[1])
    State.slots = int(re.search(r'parallel:(\d+)', yaml)[1])
    spec = re.search(r'spec_type:(\S+)', yaml)[1]
    State.spec = spec != 'none'
    check_start(State.slots)
    err(f"initializing, n_slots = {State.slots}, n_ctx_slot = {State.ctx}, kv_unified = 'true'")
    if State.spec:
        err('--spec-type ' + spec)
    host, port = flag(argv, '--address').split(':')
    serve(int(port))


def run_ollama(argv):
    if argv[0] == 'create':
        Path(os.environ['OLLAMA_MODELS']).mkdir(parents=True, exist_ok=True)
        print('created', argv[1])
        return
    State.slots = int(os.environ['OLLAMA_NUM_PARALLEL'])
    State.ctx = int(os.environ['OLLAMA_CONTEXT_LENGTH'])
    check_start(State.slots)
    serve(int(os.environ['OLLAMA_HOST'].split(':')[1]))


def run_strata(argv):
    ctx = int(flag(argv, '--max-context'))
    slots = int(flag(argv, '--batch', 1))
    check_start(slots)
    spec = '--mtp' in argv or '--draft' in argv
    print(f'INFO engine=mock spec={"mtp" if spec else "off"} loop=0 batch_slots={slots}', flush=True)
    print(f'READY {ctx} stop', flush=True)
    pending_batch = []
    for line in sys.stdin:
        parts = line.split()
        if not parts:
            continue
        if parts[0] == 'GEN':
            cap, ids = int(parts[1]), parts[4].split(',')
            toks = gen_tokens(','.join(ids), cap, spec)
            time.sleep(len(ids) * 0.00001)
            print('PP', len(ids), len(ids), 1, 1.0, flush=True)
            for t in toks:
                time.sleep(TOKEN_MS / 1000)
                print('T', int(hashlib.md5(t.encode()).hexdigest()[:4], 16), flush=True)
            print('DONE', len(toks), len(ids), 1.0, 100.0, 'length', len(toks) // 2 if spec else 0, len(toks) if spec else 0, 0, 0, 0, flush=True)
        elif parts[0] == 'BGEN':
            k, cap, ids = int(parts[1]), int(parts[2]), parts[5].split(',')
            pending_batch.append((k, cap, ids))
            if len(pending_batch) == 1:
                threading.Timer(0.05, flush_batch, (pending_batch,)).start()


def flush_batch(batch):
    time.sleep(0.02)
    items = list(batch)
    batch.clear()
    for k, cap, ids in items:
        print('PP', len(ids), len(ids), 1, 1.0, flush=True)
        print('T', 10 + k, flush=True)
        print('DONE', 1, len(ids), 1.0, 0.0, 'length', 0, 0, 0, 0, 0, flush=True)
        print('BADM', k, 1, flush=True)
    for step in range(1, max(c for _, c, _ in items)):
        time.sleep(TOKEN_MS / 1000)
        for k, cap, ids in items:
            if step < cap:
                print('BT', k, 100 + step, flush=True)
    for k, cap, ids in items:
        print('BDONE', k, cap, flush=True)


if __name__ == '__main__':
    # Undo the ignored SIGINT inherited from the background shell job.
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    kind = sys.argv[1]
    {'stock': run_stock, 'localai': run_localai, 'ollama': run_ollama, 'strata': run_strata}[kind](sys.argv[2:])
