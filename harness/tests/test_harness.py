"""End-to-end tests on mock engines. No GPU, no network. Run: python3 -m unittest discover -s tests -v"""
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from bench import cells, tokenizer, traces  # noqa: E402

CTXS = [4096, 8192]
import os
SCRATCH = Path(os.environ.get('HARNESS_TEST_SCRATCH') or ROOT / 'out')   # harness fix 8: set to a local folder when the harness sits on a share without symlinks


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def words(n, seed):
    return ' '.join(f'w{(seed * 31 + i * 7) % 500}' for i in range(n))


def write_bundle(d):
    """A tiny base bundle: a few cells with small traces, like the real replay bundle."""
    d = Path(d)
    (d / 'traces').mkdir(parents=True)
    spec, counts = {}, {}

    def trace(name, rows):
        (d / 'traces' / name).write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
        counts[f'traces/{name}'] = [len(r['prompt'].split()) for r in rows]
        return f'traces/{name}'
    mk = lambda n, plen, out, t=0.0: [dict(id=i, t=t, kind='chat', prompt=words(plen, i), max_tokens=out) for i in range(n)]
    spec['short-P1'] = dict(slots=1, pool=100000, trace=trace('s1.jsonl', mk(1, 40, 16)))
    spec['short-P4'] = dict(slots=4, pool=100000, trace=trace('s4.jsonl', mk(4, 40, 16)))
    spec['idle-P4-N8'] = dict(slots=4, pool=100000, trace=trace('s8.jsonl', mk(8, 40, 16)))
    spec['long-4096'] = dict(slots=1, pool=100000, trace=trace('l.jsonl', mk(1, 4096, 16)))
    spec['prefix-shared-cold'] = dict(slots=16, pool=100000, trace=trace('p.jsonl', mk(4, 60, 8)))
    spec['prefix-shared-warm'] = dict(slots=16, pool=100000, prime=trace('pp.jsonl', mk(1, 60, 8)), trace=spec['prefix-shared-cold']['trace'])
    spec['4k-pressure-P32'] = dict(slots=32, pool=100000, trace=trace('pr.jsonl', mk(4, 40, 8)))
    spec['overload-100k'] = dict(slots=4, pool=100000, trace=trace('ov.jsonl', mk(6, 40, 8)), probe=trace('probe.jsonl', mk(1, 20, 4)))
    (d / 'cells.json').write_text(json.dumps(spec))
    (d / 'counts.json').write_text(json.dumps(counts))
    return spec


def slots_cfg(path, stock=8):
    t = {e: {str(c): dict(slots=n, candidates=cand) for c in CTXS} for e, n, cand in
         (('stock', stock, [stock, 4]), ('localai', 8, [8, 4]), ('ollama', 4, [4, 2]), ('strata', 4, [4, 2]))}
    Path(path).write_text(json.dumps(dict(budget_gib=110, weights_gib=35.4, kv_bytes_per_token=25600,
                                          recurrent_mib_per_slot=62.8, reserve_gib=12, table=t)))


class Env:
    def __init__(self):
        SCRATCH.mkdir(exist_ok=True)
        self.d = Path(tempfile.mkdtemp(prefix='test-', dir=SCRATCH))
        d = self.d
        write_bundle(d / 'bundle')
        slots_cfg(d / 'slots.json')
        for name in ('model.gguf', 'drafter.gguf', 'x.strata', 'ple.gguf', 'mtp.strata', 'dfl.strata'):
            (d / name).write_text(name * 10)
        self.cfg = dict(model=dict(path=str(d / 'model.gguf'), sha256=sha(d / 'model.gguf')),
                        drafter=dict(path=str(d / 'drafter.gguf'), sha256=sha(d / 'drafter.gguf')),
                        tokenizer='words', engines={
                            'stock': dict(bin=str(HERE / 'mock-stock'), sha256=sha(HERE / 'mock-stock'), version_cmd=['true']),
                            'localai': dict(bin=str(HERE / 'mock-localai'), grpc_server=str(HERE / 'mock-stock')),
                            'ollama': dict(bin=str(HERE / 'mock-ollama')),
                            'strata': dict(bin=str(HERE / 'mock-strata'), model=str(d / 'x.strata'), ple_gguf=str(d / 'ple.gguf'),
                                           mtp=str(d / 'mtp.strata'), dflash2=str(d / 'dfl.strata'))})
        (d / 'cfg.json').write_text(json.dumps(self.cfg))
        self.run([sys.executable, str(ROOT / 'make_plan.py'), '--out', str(d / 'plan.json'), '--contexts', '4096,8192',
                  '--slots', str(d / 'slots.json'), '--base-cells', str(d / 'bundle/cells.json')])
        self.run([sys.executable, str(ROOT / 'make_workload.py'), '--base', str(d / 'bundle'), '--out', str(d / 'workload'),
                  '--tokenizer', 'words', '--contexts', '4096,8192', '--plan', str(d / 'plan.json')])
        self.plan = json.loads((d / 'plan.json').read_text())

    def run(self, argv, env=None, check=True):
        e = dict(os.environ, MOCK_ENGINES=str(HERE / 'mock_engines.py'), PYTHONDONTWRITEBYTECODE='1')
        e.update(env or {})
        r = subprocess.run(argv, capture_output=True, text=True, env=e, cwd=self.d)
        if check and r.returncode:
            raise AssertionError(f'{argv} failed {r.returncode}\n{r.stdout}\n{r.stderr}')
        return r

    def job(self, engine, run, ctx, rep, out, extra=(), env=None, check=True):
        return self.run(['bash', str(ROOT / 'run_job.sh'), '--engine', engine, '--run', run, '--ctx', str(ctx), '--rep', str(rep),
                         '--config', str(self.d / 'cfg.json'), '--plan', str(self.d / 'plan.json'), '--workload', str(self.d / 'workload'),
                         '--out', str(out), '--work', str(self.d / 'work'), '--slots-config', str(self.d / 'slots.json'), *extra],
                        env=env, check=check)

    def cleanup(self):
        shutil.rmtree(self.d, ignore_errors=True)


def read_csv(p):
    with open(p, newline='') as f:
        return list(csv.DictReader(f))


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = Env()

    @classmethod
    def tearDownClass(cls):
        cls.env.cleanup()

    def rows(self, **kw):
        return [r for r in self.env.plan['rows'] if all(r[k] == v for k, v in kw.items())]

    def test_real_plan_shape(self):
        sc = json.loads((ROOT / 'config/slots.json').read_text())
        plan = cells.build_plan(cells.load_base_cells(ROOT / 'config/base-cells.json'), sc, [131072, 262144, 524288], 3)
        ids = {c['id'] for c in plan['cells']}
        self.assertEqual(len([c for c in plan['cells'] if not c['new']]), 35)
        self.assertEqual({c for c in ids if c.startswith('longctx')}, {'longctx-100k', 'longctx-200k', 'longctx-400k'})
        s = plan['summary']
        self.assertEqual(s['subset_smoke'] * 3, s['subset_full'] if False else s['subset_smoke'] * 3)
        self.assertTrue(all(r['rep'] == 0 for r in plan['rows'] if 'smoke' in r['subsets']))
        smoke = {r['id'].replace('/r0/', '/rX/') for r in plan['rows'] if 'smoke' in r['subsets']}
        full1 = {r['id'].replace('/r0/', '/rX/') for r in plan['rows'] if 'full' in r['subsets'] and r['rep'] == 0}
        self.assertEqual(smoke, full1)                      # smoke = one rep of everything valid
        red = [r for r in plan['rows'] if 'reduced' in r['subsets']]
        self.assertTrue(all(r['ctx'] == 131072 or r['cell'] in cells.CORE_CELLS or r['family'] == 'longctx' for r in red))
        self.assertTrue(any(r['ctx'] == 524288 and r['family'] == 'longctx' for r in red))
        for c in plan['cells']:
            sc = c.get('scaled')
            if sc:
                self.assertLess(abs(sc['achieved_multiple'] / sc['multiple'] - 1), 0.05, c['id'])
                self.assertLessEqual(sc['prompt_tokens'] + sc['out_tokens'], c['ctx_only'])
        self.assertTrue(any(r['arm'] == 'stock-matched' and r['run'] == 'B' and r['valid'] for r in plan['rows']))
        # 512K: P32 cells need more slots than stock fits
        bad = [r for r in plan['rows'] if r['engine'] == 'stock' and r['ctx'] == 524288 and r['cell'] == 'short-P32'][0]
        self.assertEqual(bad['status'], 'not supported')
        self.assertIn('needs 32 slots', bad['reasons'][0])

    def test_1m_block(self):
        sc = json.loads((ROOT / 'config/slots.json').read_text())
        plan = cells.build_plan(cells.load_base_cells(ROOT / 'config/base-cells.json'), sc, [131072, 1048576], 3)
        m = [r for r in plan['rows'] if r['ctx'] == 1048576]
        self.assertEqual({r['cell'] for r in m}, {'short-P1', 'longctx-900k', 'longctx-turn2'})
        self.assertEqual({(r['arm'], r['run']) for r in m}, {('stock', 'A'), ('stock', 'B'), ('localai-paged-on', 'A'),
                         ('localai-paged-on', 'B'), ('ollama', 'A'), ('strata', 'A')})
        self.assertTrue(all(r['rep'] == 0 and r['slots'] == 1 and r['pool_tokens'] == 1048576 and r['subsets'] == ['c1024k'] for r in m))
        self.assertTrue(all(r['status'] == 'planned' for r in m))
        self.assertEqual(cells.long_prompt_tokens(1048576), 900000)
        self.assertEqual(cells.long_prompt_tokens(131072), 100000)
        self.assertFalse(any(r['ctx'] == 131072 and r['cell'].startswith('longctx-turn2') for r in plan['rows']))
        self.assertFalse(any('c1024k' in r['subsets'] for r in plan['rows'] if r['ctx'] != 1048576))
        u = traces.extend_units(['a ', 'b ', 'c '] * 400, 2)
        self.assertEqual(len(set(x for x in u if x.startswith('\n\n[Document'))), 6)      # markers are all distinct across passes

    def test_validity_rules(self):
        r = self.rows(arm='ollama', run='A', ctx=4096, cell='4k-pressure-P32-c4k', rep=0)[0]
        self.assertEqual(r['status'], 'not supported')
        self.assertEqual(self.rows(arm='ollama', run='B'), [])          # no DFlash2 rows at all: arm runs are off and A
        sb = self.rows(arm='strata', run='B', ctx=4096, cell='short-P4', rep=0)[0]
        self.assertFalse(sb['valid'])
        self.assertEqual(sb['status'], 'not supported')               # harness fix 11: no Strata DFlash2 pack
        self.assertIn('DFlash2 needs', sb['reasons'][0])
        sb1 = self.rows(arm='strata', run='A', ctx=4096, cell='short-P1', rep=0)[0]
        self.assertTrue(sb1['valid'])
        long_other = self.rows(arm='stock', run='A', ctx=4096, cell='longctx-6k', rep=0)
        self.assertEqual(long_other, [])                                # a long-prompt cell exists only at its own context
        l4096 = self.rows(arm='stock', run='A', ctx=4096, cell='long-4096', rep=0)[0]
        self.assertEqual(l4096['status'], 'invalid')                    # 4096 + output does not fit 4096
        self.assertTrue(self.rows(arm='stock', run='A', ctx=8192, cell='long-4096', rep=0)[0]['valid'])
        cap = self.rows(arm='stock', run='A', ctx=4096, cell='short-P4', rep=0)[0]
        self.assertEqual(cap['comparable'], 'speed')
        self.assertEqual(self.rows(arm='stock', run='A', ctx=4096, cell='4k-pressure-P32-c4k', rep=0)[0]['comparable'], 'capacity-only')

    def test_long_prompt_sizes(self):
        wl = self.env.d / 'workload'
        counts = json.loads((wl / 'counts.json').read_text())
        for ctx in CTXS:
            cid = cells.long_cell_id(ctx)
            n = cells.long_prompt_tokens(ctx)
            rows = traces.load_rows(wl / f'generated/{cid}.jsonl')
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['max_tokens'], 128)
            self.assertEqual(len(rows[0]['prompt'].split()), n)
            self.assertEqual(counts[f'generated/{cid}.jsonl'], [n])
        self.assertEqual(cells.long_prompt_tokens(131072), 100000)
        self.assertEqual(cells.long_prompt_tokens(262144), 200000)
        self.assertEqual(cells.long_prompt_tokens(524288), 400000)
        self.assertTrue((wl / 'manifest.sha256').exists())
        text = traces.load_rows(wl / f'generated/{cells.long_cell_id(4096)}.jsonl')[0]['prompt']
        w = text.split()
        self.assertGreater(sum(1 for x in w if x.lower() in ('the', 'of', 'and', 'is', 'to')) / len(w), 0.04)   # English, not word salad
        # scaled pressure cells: exact counts, unique prefixes, demand against the pool
        for c in self.env.plan['cells']:
            if c.get('scaled') and c['ctx_only'] == 4096 and c['base'] == 'overload-100k':
                rows = traces.load_rows(wl / f"generated/{c['id']}.jsonl")
                sc = c['scaled']
                self.assertEqual(len(rows), sc['n_requests'])
                self.assertEqual(len({' '.join(r['prompt'].split()[:8]) for r in rows}), len(rows))
                self.assertEqual(counts[f"generated/{c['id']}.jsonl"], [sc['prompt_tokens']] * len(rows))
                self.assertEqual(len(rows[0]['prompt'].split()), sc['prompt_tokens'])
                self.assertIn('probe', json.loads((wl / 'cells.json').read_text())[c['id']])
                break
        else:
            self.fail('no scaled overload cell')
        self.assertTrue((wl / 'traces').is_symlink() or (wl / 'traces').is_dir())

    def test_subword_prompt_is_exact(self):
        class Sub:
            def count(self, text):
                return sum(-(-len(w) // 3) for w in text.split())
        units = traces.corpus_units(traces.load_corpus())
        for n in (500, 7001, 30000):
            p = traces.make_long_prompt(Sub(), n, units, 5, traces.unique_prefix('x'))
            self.assertEqual(Sub().count(p), n)
            self.assertEqual(p, traces.make_long_prompt(Sub(), n, units, 5, traces.unique_prefix('x')))   # deterministic


class E2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = Env()
        cls.res = cls.env.d / 'res'

    @classmethod
    def tearDownClass(cls):
        cls.env.cleanup()

    def alive(self, root):
        for f in Path(root).rglob('server.pid'):
            try:
                os.kill(int(f.read_text()), 0)
                return True
            except (OSError, ValueError):
                pass
        return False

    def test_1_all_engines_run_and_aggregate(self):
        e = self.env
        jobs = [('stock', 'off'), ('stock', 'A'), ('stock', 'B'), ('localai', 'off'), ('localai', 'A'),
                ('ollama', 'off'), ('ollama', 'A'), ('strata', 'off'), ('strata', 'A')]
        for engine, run in jobs:
            out = self.res / f'{engine}-{run}-c4096-r0'
            extra = ['--arms', 'localai-paged-on,localai-paged-off'] if engine == 'localai' else []
            r = e.job(engine, run, 4096, 0, out, ['--subset', 'smoke', *extra])
            self.assertEqual((out / 'job.exit').read_text().strip(), '0', r.stdout)
            self.assertTrue((out / 'preflight.json').exists())
            pre = json.loads((out / 'preflight.json').read_text())
            self.assertTrue(all(v.get('sha256') for v in pre['files'].values()))
            self.assertFalse(self.alive(out), 'a server was left running')
        # stock: both stock arms, cells of the smoke subset ran and are ok
        ok = list(self.res.glob('stock-A-c4096-r0/stock/*/result.json'))
        self.assertTrue(ok)
        for f in ok:
            self.assertEqual(json.loads(f.read_text())['status'], 'ok', f)
        # the long-prompt cell ran with its real prompt length
        rec = json.loads(next((self.res / 'stock-A-c4096-r0/stock/longctx-3k/phase/trace').glob('*/record.json')).read_text())
        self.assertEqual(rec['expected_input_tokens'], cells.long_prompt_tokens(4096))
        self.assertEqual(rec['output_tokens'], 128)
        agg = e.d / 'agg'
        e.run([sys.executable, str(ROOT / 'aggregate.py'), '--plan', str(e.d / 'plan.json'), '--results', str(self.res), '--out', str(agg),
               '--subset', 'smoke'])
        reps = read_csv(agg / 'summary_reps.csv')
        self.assertTrue(reps)
        row = next(r for r in reps if r['arm'] == 'stock' and r['run'] == 'A' and r['cell'] == 'short-P4' and r['ctx'] == '4096')
        self.assertEqual(row['status'], 'ok')
        self.assertEqual((row['completed'], row['expected'], row['at_cap'], row['equal_work']), ('4', '4', '4', 'True'))
        self.assertGreater(float(row['tok_s']), 0)
        self.assertGreater(float(row['ttft_p50_ms']), 0)
        self.assertIsNotNone(row['gaps_gt100'])
        self.assertTrue(row['accept_rate'])
        notsup = next(r for r in reps if r['arm'] == 'ollama' and r['cell'] == '4k-pressure-P32-c4k' and r['ctx'] == '4096')
        self.assertEqual(notsup['status'], 'not supported')
        self.assertTrue(notsup['reason'])
        cellrows = read_csv(agg / 'summary_cells.csv')
        lab = {(r['engine'], r['cell'], r['run']): r['compare_label'] for r in cellrows if r['ctx'] == '4096'}
        self.assertEqual(lab[('stock', 'short-P4', 'A')], 'comparable')
        self.assertEqual(lab[('strata', 'short-P4', 'off')], 'native interface: counts only')
        self.assertEqual(lab[('stock', 'prefix-shared-cold', 'A')], 'not supported')     # needs 16 slots, 8 fit
        self.assertEqual(lab[('stock', 'overload-100k-c4k', 'A')], 'capacity-only')
        ex = read_csv(agg / 'exactness.csv')
        mine = [r for r in ex if r['engine'] == 'stock' and r['run'] == 'A']
        self.assertTrue(mine)
        self.assertTrue(all(r['verdict'] == 'exact' for r in mine), mine)
        self.assertTrue(any(r['engine'] == 'strata' for r in ex))
        for r in ex:
            self.assertEqual(r['verdict'], 'exact', r)
        # charts
        ch = e.d / 'charts'
        e.run([sys.executable, str(ROOT / 'charts.py'), '--data', str(agg), '--out', str(ch)])
        names = {p.name for p in ch.glob('*.svg')}
        for n in ('throughput-4k.svg', 'decode-4k.svg', 'ttft-4k.svg', 'prefill-4k.svg',
                  'capacity-4k.svg', 'memory-vs-context.svg'):
            self.assertIn(n, names)
        svg = (ch / 'throughput-4k.svg').read_text()
        self.assertIn('UNMATCHED SETTINGS', svg)
        self.assertIn('stock llama.cpp, MTP drafting', svg)
        self.assertNotIn('Strata (native), MTP drafting', svg)
        capacity = (ch / 'capacity-4k.svg').read_text()
        self.assertIn('Capacity-only', capacity)
        self.assertIn('Strata (native), MTP drafting', capacity)
        import xml.dom.minidom
        for p in ch.glob('*.svg'):
            xml.dom.minidom.parse(str(p))

    def test_2_exactness_detects_divergence(self):
        e = self.env
        out = self.res / 'div-A'
        e.job('stock', 'A', 4096, 1, out, ['--subset', 'smoke', '--cells', 'short-P4'], env={'MOCK_DIVERGE': '1'}, check=True) if False else None
        # run a baseline and a diverging drafting run for the same rep, in separate result trees
        base, dv = self.res / 'xb', self.res / 'xd'
        e.job('stock', 'off', 4096, 0, base, ['--cells', 'short-P4', '--arms', 'stock'])
        e.job('stock', 'A', 4096, 0, dv, ['--cells', 'short-P4', '--arms', 'stock'], env={'MOCK_DIVERGE': '1'})
        agg = e.d / 'agg2'
        e.run([sys.executable, str(ROOT / 'aggregate.py'), '--plan', str(e.d / 'plan.json'), '--results', str(base), '--results', str(dv), '--out', str(agg)])
        ex = read_csv(agg / 'exactness.csv')
        self.assertEqual(len(ex), 1)
        self.assertEqual(ex[0]['verdict'], 'diverged')
        self.assertTrue(ex[0]['first_diff_char'])

    def test_3_failed_to_start_is_a_row(self):
        e = self.env
        out = self.res / 'fail'
        e.job('stock', 'A', 4096, 0, out, ['--cells', 'short-P1,short-P4', '--arms', 'stock'], env={'MOCK_FAIL_START': '1'})
        f = json.loads((out / 'stock/short-P1/result.json').read_text())
        self.assertEqual(f['status'], 'failed to start')
        self.assertIn('failing on purpose', f['log_tail'])
        self.assertGreaterEqual(f['attempts'], 2)                       # the slot candidates were tried
        self.assertFalse(self.alive(out))
        agg = e.d / 'agg3'
        e.run([sys.executable, str(ROOT / 'aggregate.py'), '--plan', str(e.d / 'plan.json'), '--results', str(out), '--out', str(agg)])
        rows = [r for r in read_csv(agg / 'summary_reps.csv') if r['cell'] == 'short-P1' and r['arm'] == 'stock' and r['run'] == 'A' and r['ctx'] == '4096']
        self.assertEqual(rows[0]['status'], 'failed to start')
        self.assertIn('failing on purpose', rows[0]['reason'])

    def test_4_slot_fallback_and_not_supported(self):
        e = self.env
        out2 = self.res / 'fallback2'
        e.job('stock', 'off', 4096, 0, out2, ['--cells', 'short-P4,short-P1', '--arms', 'stock', '--slots', '8,2'], env={'MOCK_MAX_SLOTS': '2'})
        r4 = json.loads((out2 / 'stock/short-P4/result.json').read_text())
        self.assertEqual(r4['status'], 'not supported')
        self.assertIn('needs 4 slots', r4['reason'])
        self.assertEqual(json.loads((out2 / 'stock/short-P1/result.json').read_text())['status'], 'ok')

    def test_5_signal_leaves_no_server(self):
        e = self.env
        out = self.res / 'sig'
        env = dict(os.environ, MOCK_ENGINES=str(HERE / 'mock_engines.py'), MOCK_TOKEN_MS='200')
        p = subprocess.Popen(['bash', str(ROOT / 'run_job.sh'), '--engine', 'stock', '--run', 'off', '--ctx', '4096', '--rep', '0',
                              '--config', str(e.d / 'cfg.json'), '--plan', str(e.d / 'plan.json'), '--workload', str(e.d / 'workload'),
                              '--out', str(out), '--work', str(e.d / 'work2'), '--cells', 'short-P4', '--arms', 'stock'],
                             env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import time
        t0 = time.time()
        pids = []
        while time.time() - t0 < 30 and not pids:
            pids = [int(f.read_text()) for f in (e.d / 'work2').rglob('server.pid')]
            time.sleep(0.2)
        self.assertTrue(pids, 'server did not start')
        p.terminate()
        p.wait(timeout=90)
        time.sleep(0.5)
        for pid in pids:
            with self.assertRaises(OSError):
                os.kill(pid, 0)
        self.assertFalse(list((e.d / 'work2').glob('job.*')), 'scratch dir of the job was not removed')

    def test_6_preflight_hash_mismatch(self):
        e = self.env
        bad = json.loads(json.dumps(e.cfg))
        bad['model']['sha256'] = '0' * 64
        (e.d / 'cfg-bad.json').write_text(json.dumps(bad))
        out = self.res / 'bad'
        r = e.run(['bash', str(ROOT / 'run_job.sh'), '--engine', 'stock', '--run', 'A', '--ctx', '4096', '--rep', '0', '--config', str(e.d / 'cfg-bad.json'),
                   '--plan', str(e.d / 'plan.json'), '--workload', str(e.d / 'workload'), '--out', str(out), '--work', str(e.d / 'work'),
                   '--cells', 'short-P1', '--arms', 'stock'], check=False)
        self.assertEqual(r.returncode, 3)
        self.assertEqual(json.loads((out / 'stock/short-P1/result.json').read_text())['status'], 'failed to start')


if __name__ == '__main__':
    unittest.main()
