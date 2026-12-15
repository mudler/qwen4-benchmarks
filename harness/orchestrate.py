#!/usr/bin/env python3
"""Run one job: one rep of one engine, one run (off, A, B) and one context, over the planned cells.

  python3 orchestrate.py preflight --config CFG --engine E --run R --out OUT
  python3 orchestrate.py run --plan plan.json --workload DIR --config CFG --engine E --run R --ctx N --rep K
                             --out OUT --work SCRATCH [--subset smoke|reduced|full] [--cells a,b] [--arms x,y]

It starts a fresh server for every server group of the plan, runs the cells of that group, stops the server,
and writes OUT/<arm>/<cell>/result.json for every planned row. A server that does not start gives rows with
status 'failed to start' and the log tail. No server is left running: every exit path stops it.
"""
import argparse
import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bench import adapters, cells as cellmod, client, memsample, strata, tokenizer  # noqa: E402

PREFILL_RE = re.compile(r'prompt eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*(?:tokens|token)')


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def tail(path, n=40):
    try:
        return '\n'.join(Path(path).read_text(errors='replace').splitlines()[-n:])
    except OSError:
        return ''


def json_dump(path, obj):
    Path(path).write_text(json.dumps(obj, indent=1, ensure_ascii=False, allow_nan=False) + '\n')


# ---- preflight --------------------------------------------------------------

def engine_files(cfg, engine, run):
    e = cfg['engines'][engine]
    files = {'model': cfg['model']}
    if run == 'B' and engine != 'ollama':
        if engine == 'strata':
            files['dflash2'] = {'path': e.get('dflash2'), 'sha256': e.get('dflash2_sha256')}
        else:
            files['drafter'] = cfg.get('drafter')
    files['bin'] = {'path': e['bin'], 'sha256': e.get('sha256')}
    if engine == 'localai':
        files['grpc_server'] = {'path': e.get('grpc_server'), 'sha256': e.get('grpc_server_sha256')}
    if engine == 'strata':
        for k in ('model', 'ple_gguf', 'mtp'):
            files['strata_' + k] = {'path': e.get(k), 'sha256': e.get(k + '_sha256')}
    return {k: v for k, v in files.items() if v and v.get('path')}


def preflight(cfg, engine, run, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows, bad = {}, []
    for name, f in engine_files(cfg, engine, run).items():
        path = Path(f['path'])
        if not path.is_file():
            rows[name] = dict(path=str(path), error='missing')
            bad.append(f'{name}: missing')
            continue
        digest = sha256_file(path)
        want = f.get('sha256')
        rows[name] = dict(path=str(path), size=path.stat().st_size, sha256=digest, expected=want,
                          ok=(want is None or want == digest))
        if f.get('size') and f['size'] != path.stat().st_size:
            rows[name]['ok'] = False
        if not rows[name]['ok']:
            bad.append(f'{name}: hash or size mismatch')
    info = dict(engine=engine, run=run, files=rows, host=os.uname()._asdict() if hasattr(os.uname(), '_asdict') else list(os.uname()),
                time=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
    e = cfg['engines'][engine]
    info['version_label'] = e.get('version_label')
    for key in ('version_cmd', 'help_cmd'):
        if e.get(key):
            try:
                r = subprocess.run(e[key], capture_output=True, text=True, timeout=60)
                info[key] = (r.stdout + r.stderr)[-4000:]
            except (OSError, subprocess.SubprocessError) as exc:
                info[key] = f'failed: {exc!r}'
    try:
        info['gpu'] = subprocess.run(['nvidia-smi', '-L'], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        info['gpu'] = None
    json_dump(out / 'preflight.json', info)
    return bad


# ---- server -----------------------------------------------------------------

class StartFailure(RuntimeError):
    pass


class HttpServer:
    def __init__(self, adapter, info, app, log, env_extra=None):
        self.adapter, self.info, self.app, self.log = adapter, info, Path(app), Path(log)
        self.port = free_port()
        self.p = adapter.params(info, self.port, self.app)
        self.proc = None
        self.env_extra = env_extra or {}

    def start(self, timeout):
        a = self.adapter
        self.app.mkdir(parents=True, exist_ok=True)
        a.prepare(self.p, self.info)
        argv = a.argv(self.p, self.info)
        env = dict(os.environ)
        env.update(a.ecfg.get('env', {}))
        env.update(a.env(self.p, self.info))
        env.update(self.env_extra)
        (self.log.parent / (self.log.name + '.argv')).write_text(' '.join(argv) + '\n')
        with self.log.open('ab') as lf:
            self.proc = subprocess.Popen(argv, stdout=lf, stderr=subprocess.STDOUT, env=env, cwd=self.app,
                                         start_new_session=True)
        (self.app / 'server.pid').write_text(f'{self.proc.pid}\n')
        url = f'http://127.0.0.1:{self.port}{a.health}'
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rc = self.proc.poll()
            if rc is not None:
                raise StartFailure(f'server exited with code {rc} before it was ready')
            try:
                with urllib.request.urlopen(url, timeout=5) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            raise StartFailure(f'no healthy answer from {a.health} in {timeout} s')
        if a.engine == 'localai':
            # harness fix 9: LocalAI answers /readyz before the model is loaded; the load (and any out-of-memory kill by the guard)
            # happened inside the warmup request, so no slot fallback was tried. Force the load here.
            body = json.dumps(dict(model=self.p['alias'], prompt='Hello', max_tokens=2, temperature=0)).encode()
            try:
                rq = urllib.request.Request(f'http://127.0.0.1:{self.port}/v1/completions', body, {'Content-Type': 'application/json'})
                urllib.request.urlopen(rq, timeout=timeout).read()
            except Exception as exc:
                raise StartFailure(f'model load request failed: {exc!r}')
        for cmd in a.post_start(self.p, self.info):
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=self.app)
            with self.log.open('a') as lf:
                lf.write(f'\n[post-start] {cmd}\n{r.stdout}{r.stderr}\n')
            if r.returncode:
                raise StartFailure(f'post-start command failed: {cmd[:3]} rc={r.returncode}')

    @property
    def pid(self):
        return self.proc.pid if self.proc else None

    def stop(self):
        stop_group(self.proc)
        self.proc = None


def descendants(pid):
    """All descendant PIDs of pid (harness fix 10: LocalAI starts its backend as a child that can outlive a killed parent)."""
    kids = {}
    for d in Path('/proc').iterdir():
        if d.name.isdigit():
            try:
                stat = (d / 'stat').read_text()
                ppid = int(stat[stat.rindex(')') + 2:].split()[1])
                kids.setdefault(ppid, []).append(int(d.name))
            except (OSError, ValueError):
                pass
    out, todo = [], [pid]
    while todo:
        for k in kids.get(todo.pop(), []):
            out.append(k)
            todo.append(k)
    return out


def wait_memory(min_gib=85, timeout=150):
    """Wait until MemAvailable is back above min_gib (a killed server frees its memory a few seconds later)."""
    # The test engines load no weights. Small test hosts may never have 85 GiB free.
    if os.environ.get('MOCK_ENGINES') == str(HERE / 'tests' / 'mock_engines.py'):
        return True
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if memsample.read_meminfo().get('MemAvailable', 0) / 1024 >= min_gib:
            return True
        time.sleep(1)
    return False


def stop_group(proc):
    if proc is None:
        return
    kids = descendants(proc.pid)
    try:
        os.killpg(proc.pid, signal.SIGINT)
    except OSError:
        pass
    for _ in range(300):
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    try:
        os.killpg(proc.pid, signal.SIGKILL)       # also reaps children that ignore SIGINT
    except OSError:
        pass
    for k in kids + descendants(proc.pid):          # children in another process group
        try:
            os.kill(k, signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        pass


class NativeServer:
    def __init__(self, adapter, info, app, log, env_extra=None):
        self.adapter, self.info, self.app, self.log = adapter, info, Path(app), Path(log)
        self.p = adapter.params(info, 0, self.app)
        self.session = None
        self.env_extra = env_extra or {}

    def start(self, timeout):
        self.app.mkdir(parents=True, exist_ok=True)
        argv = self.adapter.argv(self.p, self.info)
        env = dict(os.environ)
        env.update(self.adapter.ecfg.get('env', {}))
        env.update(self.env_extra)
        (self.log.parent / (self.log.name + '.argv')).write_text(' '.join(argv) + '\n')
        try:
            self.session = strata.NativeSession(argv, env, self.log, self.log.parent / 'events.log', timeout)
        except (strata.EngineError, OSError) as exc:
            raise StartFailure(repr(exc))
        self.session.scratch = str(self.app)
        rd = getattr(self.session, 'ready', None)       # harness fix 12: the engine must report the context that was asked for
        if rd and len(rd) > 1 and rd[1].isdigit() and int(rd[1]) != int(self.info['ctx']):
            line = ' '.join(rd)
            self.stop()
            raise StartFailure(f"CONTEXT CLAMPED: engine says '{line}', asked for {self.info['ctx']}")
        (self.app / 'server.pid').write_text(f'{self.session.proc.pid}\n')

    @property
    def pid(self):
        return self.session.proc.pid if self.session else None

    def stop(self):
        if self.session:
            self.session.close()
            self.session = None


# ---- cells ------------------------------------------------------------------

def phase_rows(workload, cell, cj, counts):
    spec = cj[cell]
    out = {}
    for name, key in (('trace', 'trace'), ('prime', 'prime'), ('incumbents', 'incumbents'), ('probe', 'probe')):
        if key in spec:
            rows = [json.loads(x) for x in (workload / spec[key]).read_text().splitlines() if x.strip()]
            out[name] = (rows, counts[spec[key]])
    return out, spec


def run_cell(server, adapter, row, workload, cj, counts, tk, cell_out, mem_path, timeout):
    cell_out.mkdir(parents=True, exist_ok=True)
    phases, spec = phase_rows(workload, row['cell'], cj, counts)
    log_before = server.log.stat().st_size if server.log.exists() else 0
    t0 = time.time()
    res = dict(plan_id=row['id'], engine=row['engine'], arm=row['arm'], run=row['run'], ctx=row['ctx'],
               rep=row['rep'], cell=row['cell'], slots=row['slots'], pool_tokens=row['pool_tokens'],
               interface=adapter.interface, status='ok', reason=None)
    try:
        if adapter.interface == 'native':
            session = server.session
            session.warmup(tk)
            rows, _ = phases['trace']
            summary = session.run(rows, tk, cell_out, row['rep'])
            summary['cell'] = row['cell']
            summary['phases']['trace']['expected'] = len(rows)
        else:
            target = dict(api=adapter.api, host='127.0.0.1', port=server.port,
                          body_fn=adapter.body_fn(server.p, server.info, row['family']))
            summary = client.execute(row['cell'], phases, target, tk, cell_out / 'phase', row['rep'],
                                     timeout=timeout, spec=spec)
            for f in ('summary.json',):
                (cell_out / f).write_text((cell_out / 'phase' / f).read_text())
        res['invalid_reason'] = summary.get('invalid_reason')
        if res['invalid_reason']:
            res.update(status='error', reason=res['invalid_reason'])
    except Exception as exc:
        res.update(status='error', reason=repr(exc))
    t1 = time.time()
    res.update(wall_start=t0, wall_end=t1, memory=memsample.peak(mem_path, t0, t1))
    if server.log.exists():
        with server.log.open('rb') as f:
            f.seek(log_before)
            text = f.read().decode(errors='replace')
        res['spec_log'] = adapters.spec_evidence(text)
        res['server_prefill'] = [dict(ms=float(a), tokens=int(b)) for a, b in PREFILL_RE.findall(adapters.ANSI.sub('', text))]
    json_dump(cell_out / 'result.json', res)
    return res


def server_info(row, slots, pool):
    return dict(arm=row['arm'], run=row['run'], ctx=row['ctx'], slots=slots, pool=pool)


def stage(cfg, engine, dest):
    """Copy the engine executables to dest (a filesystem that allows exec) and return the config with new paths."""
    import shutil
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    e = cfg['engines'][engine]
    for key in ('bin', 'grpc_server'):
        if e.get(key):
            target = dest / Path(e[key]).name
            shutil.copy2(e[key], target)
            target.chmod(0o755)
            e[key] = str(target)
    return cfg


def fail_all(a, reason):
    plan = json.loads(Path(a.plan).read_text())
    out = Path(a.out)
    n = 0
    for r in plan['rows']:
        if (r['engine'], r['run'], r['ctx'], r['rep']) == (a.engine, a.run, a.ctx, a.rep) and r['valid'] \
                and (not a.subset or a.subset in r['subsets']):
            d = out / r['arm'] / r['cell']
            d.mkdir(parents=True, exist_ok=True)
            json_dump(d / 'result.json', dict(plan_id=r['id'], status='failed to start', reason=reason, log_tail='',
                                               engine=r['engine'], arm=r['arm'], run=r['run'], ctx=r['ctx'], rep=r['rep'], cell=r['cell']))
            n += 1
    return n


def run_job(a):
    if a.fail_all:
        return fail_all(a, a.fail_all)
    cfg = json.loads(Path(a.config).read_text())
    plan = json.loads(Path(a.plan).read_text())
    workload = Path(a.workload)
    cj = json.loads((workload / 'cells.json').read_text())
    counts = json.loads((workload / 'counts.json').read_text())
    slots_cfg = json.loads(Path(a.slots_config).read_text())
    commands = adapters.load_commands(a.commands)
    out, work = Path(a.out), Path(a.work)
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    adapter = adapters.make(a.engine, cfg, commands)
    cells_filter = set(x for x in (a.cells or '').split(',') if x)
    arms_filter = set(x for x in (a.arms or '').split(',') if x)
    rows = [r for r in plan['rows'] if r['engine'] == a.engine and r['run'] == a.run and r['ctx'] == a.ctx
            and r['rep'] == a.rep and (not a.subset or a.subset in r['subsets'])
            and (not cells_filter or r['cell'] in cells_filter) and (not arms_filter or r['arm'] in arms_filter)]
    arm_order = [x for x in cellmod.arms_table() if any(r['arm'] == x for r in rows)]
    k = a.rep % len(arm_order) if arm_order else 0
    arm_order = arm_order[k:] + arm_order[:k]                      # rotate arms per rep
    groups = {}
    for r in rows:
        groups.setdefault(r['server_key'], []).append(r)
    ordered = sorted(groups.values(), key=lambda g: (arm_order.index(g[0]['arm']), min(x['order'] for x in g)))
    # write the non-runnable rows as results so that every planned row has a result file
    for r in rows:
        if not r['valid']:
            d = out / r['arm'] / r['cell']
            d.mkdir(parents=True, exist_ok=True)
            json_dump(d / 'result.json', dict(plan_id=r['id'], status=r['status'], reason='; '.join(r['reasons']),
                                               engine=r['engine'], arm=r['arm'], run=r['run'], ctx=r['ctx'], rep=r['rep'], cell=r['cell']))
    tk = tokenizer.load(cfg.get('tokenizer', 'words')) if cfg.get('tokenizer') != 'self' else None
    summary = dict(groups=0, failed_to_start=0, cells=0)
    for g in ordered:
        g = sorted([x for x in g if x['valid']], key=lambda x: x['order'])
        if not g:
            continue
        first = g[0]
        gdir = out / first['arm'] / ('_server-' + hashlib.sha1(first['server_key'].encode()).hexdigest()[:8])
        gdir.mkdir(parents=True, exist_ok=True)
        summary['groups'] += 1
        plan_cap = plan['capacity'][a.engine][str(a.ctx)]
        if a.slots:
            cands = [int(x) for x in a.slots.split(',')]
        elif first['fixed_slots']:
            cands = [first['slots']]                                # pressure cells fix their own slots
        else:
            cands = [first['slots']] + [c for c in plan_cap['candidates'] if c < first['slots']]
        server, attempts, started = None, [], None
        for slots in cands:
            pool = first['pool_tokens'] if slots == first['slots'] else cellmod.capacity(slots_cfg, a.engine, a.ctx, slots)['pool_tokens']
            info = server_info(first, slots, pool)
            log = gdir / f'server-s{slots}.log'
            cls = NativeServer if adapter.interface == 'native' else HttpServer
            server = cls(adapter, info, work / f'app-{os.getpid()}-{summary["groups"]}-{slots}', log)
            try:
                server.start(a.start_timeout)
                started = (server, slots, pool)
                break
            except StartFailure as exc:
                attempts.append(dict(slots=slots, error=str(exc), log_tail=tail(log)))
                server.stop()
                wait_memory()
            except BaseException:
                server.stop()
                raise
        if not started:
            json_dump(gdir / 'startup.json', dict(status='failed to start', attempts=attempts))
            summary['failed_to_start'] += 1
            for r in g:
                d = out / r['arm'] / r['cell']
                d.mkdir(parents=True, exist_ok=True)
                json_dump(d / 'result.json', dict(plan_id=r['id'], status='failed to start', engine=r['engine'], arm=r['arm'],
                                                   run=r['run'], ctx=r['ctx'], rep=r['rep'], cell=r['cell'], slots=attempts[-1]['slots'] if attempts else None,
                                                   reason=attempts[-1]['error'] if attempts else 'no slot candidate', attempts=len(attempts),
                                                   log_tail=attempts[-1]['log_tail'] if attempts else ''))
            continue
        server, slots, pool = started
        sampler = memsample.Sampler(gdir / 'memory.jsonl', server.pid, a.mem_interval)
        sampler.start()
        try:
            text = server.log.read_text(errors='replace') if server.log.exists() else ''
            lay = adapters.layout_evidence(text)
            warn = []
            if lay.get('n_slots') not in (None, slots) and first['engine'] in ('stock', 'localai'):
                warn.append(f"n_slots {lay['n_slots']} != {slots}")
            argv_text = (gdir / (server.log.name + '.argv')).read_text()
            if lay.get('n_ctx_seq') not in (None, a.ctx):      # harness fix 12: record a silent clamp of the context
                warn.append(f"CONTEXT CLAMPED: n_ctx_seq {lay['n_ctx_seq']} != {a.ctx}")
            if a.run in ('A', 'B') and first['engine'] == 'stock' and '--spec-type' not in argv_text:
                warn.append('spec flag absent')
            if a.run == 'off' and '--spec-type' in argv_text:
                warn.append('spec flag present in an off run')
            json_dump(gdir / 'startup.json', dict(status='started', slots=slots, pool_tokens=pool, attempts=attempts,
                                                   layout=lay, gate_warn=warn, argv=(gdir / (server.log.name + '.argv')).read_text().strip()))
            tkk = tk or tokenizer.ServerTokenizer(f'http://127.0.0.1:{server.port}')
            for r in g:
                d = out / r['arm'] / r['cell']
                if r['slots_needed'] > slots:
                    d.mkdir(parents=True, exist_ok=True)
                    json_dump(d / 'result.json', dict(plan_id=r['id'], status='not supported', engine=r['engine'], arm=r['arm'], run=r['run'],
                                                       ctx=r['ctx'], rep=r['rep'], cell=r['cell'],
                                                       reason=f"needs {r['slots_needed']} slots, server started with {slots}"))
                    continue
                if d.exists() and (d / 'result.json').exists() and json.loads((d / 'result.json').read_text()).get('status') == 'ok':
                    continue                                          # resume: keep finished cells
                if d.exists():
                    for old in d.iterdir():
                        if old.is_file():
                            old.unlink()
                        else:
                            import shutil
                            shutil.rmtree(old)
                res = run_cell(server, adapter, dict(r, slots=slots, pool_tokens=pool), workload, cj, counts, tkk, d,
                               gdir / 'memory.jsonl', a.request_timeout)
                summary['cells'] += 1
                print(f"{r['id']}: {res['status']}", flush=True)
        finally:
            sampler.stop()
            server.stop()
            wait_memory()
    json_dump(out / 'job-summary.json', summary)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('preflight', 'run'):
        s = sub.add_parser(name)
        s.add_argument('--config', required=True)
        s.add_argument('--engine', required=True)
        s.add_argument('--run', required=True, choices=['off', 'A', 'B'])
        s.add_argument('--out', required=True)
    r = sub.choices['run']
    r.add_argument('--plan', required=True)
    r.add_argument('--workload', required=True)
    r.add_argument('--work', required=True, help='scratch directory (app dirs of the servers)')
    r.add_argument('--ctx', type=int, required=True)
    r.add_argument('--rep', type=int, required=True)
    r.add_argument('--subset', default='')
    r.add_argument('--cells', default='')
    r.add_argument('--arms', default='')
    r.add_argument('--slots', default='', help='override the slot candidates, comma list')
    r.add_argument('--slots-config', default=str(HERE / 'config/slots.json'))
    r.add_argument('--commands', default='')
    r.add_argument('--start-timeout', type=int, default=240)   # harness fix 5: was 1800 (a stuck start held the GPU for 30 min per slot candidate)
    r.add_argument('--request-timeout', type=int, default=900)
    r.add_argument('--mem-interval', type=float, default=2.0)
    r.add_argument('--fail-all', default='', help='write failed to start rows with this reason and do not start a server')
    st = sub.add_parser('stage')
    st.add_argument('--config', required=True)
    st.add_argument('--engine', required=True)
    st.add_argument('--dest', required=True)
    st.add_argument('--out-config', required=True)
    a = ap.parse_args(argv)
    if a.cmd == 'stage':
        cfg = stage(json.loads(Path(a.config).read_text()), a.engine, a.dest)
        json_dump(a.out_config, cfg)
        return 0
    cfg = json.loads(Path(a.config).read_text())
    if a.cmd == 'preflight':
        bad = preflight(cfg, a.engine, a.run, a.out)
        for b in bad:
            print('PREFLIGHT FAIL:', b, file=sys.stderr)
        return 3 if bad else 0
    signal.signal(signal.SIGTERM, lambda *x: sys.exit(143))
    run_job(a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
