"""Cell catalog, engine capacity and the cell x engine x run x context x rep plan."""
import json
import math
import re
from pathlib import Path

KV_SHARE = 100000 / 131072          # long-prompt cells fill this share of the context
CORE_CELLS = ['short-P1', 'short-P8', 'short-P16', 'idle-P16-N16', 'busy-P16-N16', 'long-4096',
              'long-65536', 'prefix-shared-warm', 'mixed-32k', '4k-fit-P16']
OFF_CELLS = ['short-P1', 'short-P4', 'short-P16', 'long-4096', 'long-65536']   # plus long-prompt cells
PREFILL_CELLS = ['long-4096', 'long-16384', 'long-65536', 'short-P32', 'idle-P32-N32',
                 'busy-P16-N32', 'mixed-32k', 'prefix-shared-warm', 'prefix-unique-warm']
CAPACITY_ONLY = {'4k-pressure-P32', 'recovery-16k', 'overload-100k', 'mixed-32k', 'mixed-original',
                 'osteady8', 'osteady16'}
PRESSURE = {'4k-pressure-P32', 'overload-100k', 'recovery-16k'}
LONG_OUT = 128                      # output tokens of the new long-prompt cells
C1M = 1048576                       # the 1M block (own context block c1024k, harness fix 12): one slot, three cells, runs A and B only
LONG_TOKENS_1M = 900000
M1_CELLS = ('short-P1', 'longctx-900k', 'longctx-turn2')
M1_ARMS = {'stock': ('A', 'B'), 'localai-paged-on': ('A', 'B'), 'ollama': ('A',), 'strata': ('A',)}


def long_prompt_tokens(ctx):
    return LONG_TOKENS_1M if ctx >= C1M else int(ctx * KV_SHARE)


def long_cell_id(ctx):
    return f'longctx-{long_prompt_tokens(ctx) // 1000}k'


def meta(cell_id, spec):
    """Workload facts of one base cell, from its name (see references/matrix-cells.md of the method)."""
    P = spec['slots']
    m = dict(n_requests=None, in_tokens=None, out_tokens=None, arrival='simultaneous',
             incumbents=0, prime=False, probe=False, family='other')
    if (x := re.fullmatch(r'short-P(\d+)', cell_id)):
        m.update(n_requests=int(x[1]), in_tokens=128, out_tokens=128, family='short')
    elif (x := re.fullmatch(r'(idle|busy)-P(\d+)-N(\d+)', cell_id)):
        m.update(n_requests=int(x[3]), in_tokens=128, out_tokens=128, family=x[1],
                 incumbents=P // 2 if x[1] == 'busy' else 0)
    elif (x := re.fullmatch(r'long-(\d+)', cell_id)):
        m.update(n_requests=1, in_tokens=int(x[1]), out_tokens=256, family='long')
    elif (x := re.fullmatch(r'4k-(fit|pressure)-P(\d+)', cell_id)):
        m.update(n_requests=int(x[2]), in_tokens=4096, out_tokens=256, family='4k-' + x[1])
    elif cell_id.startswith('prefix-'):
        m.update(n_requests=16, in_tokens=544, out_tokens=128, family='prefix', prime=cell_id.endswith('warm'))
    elif cell_id.startswith('mixed-'):
        m.update(n_requests=9 if cell_id == 'mixed-32k' else None, arrival='staggered', family='mixed',
                 in_tokens=32768 if cell_id == 'mixed-32k' else None)
    elif cell_id in ('osteady8', 'osteady16'):
        m.update(n_requests=32 if cell_id == 'osteady8' else 64, arrival='staggered', family='osteady')
    elif cell_id == 'overload-100k':
        m.update(n_requests=32, in_tokens=6004, out_tokens=1024, family='overload', probe=True)
    elif cell_id == 'recovery-16k':
        m.update(n_requests=16, in_tokens=1504, out_tokens=768, family='recovery', probe=True)
    return m


def scale_pressure(base, ctx, pool):
    """Offered load of a pressure cell at one context.

    The original cell offered a KV demand of `multiple` x the pool (pool 100000 or 16384). Keep that multiple against the
    pool that fits at this context: scale the prompt length, and the request count when a prompt would not fit the context."""
    n0, out = base['n_requests'], base['out_tokens']
    multiple = base['demand_tokens'] / base['pool_base']
    demand = multiple * pool
    length = int(demand / n0) - out
    cap = int(0.9 * ctx) - out
    n = n0
    if length > cap:
        length = cap
        n = math.ceil(demand / (length + out))
    length = max(64, length)
    return dict(pool_tokens=pool, orig_pool=base['pool_base'], multiple=round(multiple, 3), n_requests=n,
                prompt_tokens=length, out_tokens=out, slots=base['slots_needed'], demand_tokens=n * (length + out),
                achieved_multiple=round(n * (length + out) / pool, 3))


def build_catalog(base_cells, contexts, slots_cfg=None):
    """Return an ordered list of cell dicts: base cells, the long-prompt cells and the scaled pressure cells per context."""
    cells = []
    for cid, spec in base_cells.items():
        m = meta(cid, spec)
        cls = 'pressure' if cid in PRESSURE else ('fit' if '-fit-' in cid else 'normal')
        demand = (m['n_requests'] * (m['in_tokens'] + m['out_tokens'])
                  if m['n_requests'] and m['in_tokens'] and m['out_tokens'] else None)
        cells.append(dict(id=cid, new=False, slots_needed=spec['slots'], pool_base=spec['pool'], pool_class=cls,
                          comparable='capacity-only' if cid in CAPACITY_ONLY else 'speed',
                          fresh_server=cls == 'pressure' or cid.startswith('prefix-'),
                          demand_tokens=demand, superseded=cls == 'pressure', **m))
    for ctx in contexts:
        if ctx >= C1M:        # the second turn: same long prompt plus a short question, 128 output tokens (prompt cache reuse)
            cells.append(dict(id='longctx-turn2', new=True, slots_needed=1, pool_base=None, pool_class='normal',
                              comparable='speed', fresh_server=False, ctx_only=ctx, n_requests=1,
                              in_tokens=long_prompt_tokens(ctx) + 14, out_tokens=LONG_OUT, arrival='simultaneous',
                              incumbents=0, prime=False, probe=False, family='longctx2',
                              demand_tokens=long_prompt_tokens(ctx) + 14 + LONG_OUT))
        cells.append(dict(id=long_cell_id(ctx), new=True, slots_needed=1, pool_base=None, pool_class='normal',
                          comparable='speed', fresh_server=False, ctx_only=ctx, n_requests=1,
                          in_tokens=long_prompt_tokens(ctx), out_tokens=LONG_OUT, arrival='simultaneous',
                          incumbents=0, prime=False, probe=False, family='longctx',
                          demand_tokens=long_prompt_tokens(ctx) + LONG_OUT))
    for base in [c for c in cells if c.get('superseded')]:
        for ctx in [c for c in contexts if c < C1M]:
            pool = capacity(slots_cfg, 'stock', ctx)['pool_tokens'] if slots_cfg else ctx
            sc = scale_pressure(base, ctx, pool)
            cells.append(dict(base, id=f"{base['id']}-c{ctx // 1024}k", new=True, superseded=False, base=base['id'],
                              ctx_only=ctx, scaled=sc, n_requests=sc['n_requests'], in_tokens=sc['prompt_tokens'],
                              demand_tokens=sc['demand_tokens'], pool_base=pool))
    order = {'short': 0, 'long': 1, 'longctx': 2, '4k-fit': 3, 'idle': 4, 'busy': 5, 'prefix': 6,
             'longctx2': 2, 'mixed': 7, 'osteady': 8, '4k-pressure': 9, 'overload': 10, 'recovery': 11}
    for c in cells:
        # cold prefix cells must run before the warm ones on the same server (also fresh, so only for tidy logs)
        c['order'] = order.get(c['family'], 20) * 10 + (1 if c['id'].endswith('warm') else 0) + (2 if c['id'].endswith('turn2') else 0)
    return cells


def capacity(slots_cfg, engine, ctx, slots=None):
    """Slots and KV pool tokens for one engine at one per-request maximum context."""
    e = slots_cfg['table'][engine][str(ctx)]
    slots = slots or e['candidates'][0]
    per_slot = slots_cfg['recurrent_mib_per_slot'] / 1024
    free = slots_cfg['budget_gib'] - slots_cfg['weights_gib'] - slots_cfg['reserve_gib'] - slots * per_slot
    budget_tokens = int(max(free, 0) * 2**30 / slots_cfg['kv_bytes_per_token'])
    mm = slots_cfg.get('mem_model')
    if engine in ('stock', 'localai') and mm:
        # harness fix 7: measured memory model (compute buffers grow with slots x pool, see slots.json)
        room = mm['total_gib'] - mm['margin_gib'] - mm['error_gib'] - mm['base_gib'] - mm['burst_gib']
        pmax = int(1e6 * room / (mm['per_mtok_gib'] + mm['per_slot_mtok_gib'] * slots))
        budget_tokens = pmax
        pool = max(ctx, min(slots * ctx, pmax, e.get('pool', pmax)))      # harness fix 7b: row cap = largest measured pool
    elif engine in ('stock', 'localai'):
        pool = max(ctx, min(slots * ctx, budget_tokens))       # unified pool, shared by all slots
    else:
        pool = slots * ctx                                       # per-slot allocation
    return dict(slots=slots, candidates=e['candidates'], pool_tokens=pool, ctx_per_request=ctx,
                kv_budget_tokens=budget_tokens)


# ---- arms -----------------------------------------------------------------

def arms_table():
    """arm -> dict(engine, runs, cells). cells: 'all', 'core' or 'prefill' or 'capacity'."""
    a = {
        'stock': dict(engine='stock', runs=['off', 'A', 'B'], cells='all'),
        'stock-matched': dict(engine='stock', runs=['A', 'B'], cells='core'),
        'localai-paged-on': dict(engine='localai', runs=['off', 'A', 'B'], cells='all'),
        'localai-paged-off': dict(engine='localai', runs=['A'], cells='paging'),
        'ollama': dict(engine='ollama', runs=['off', 'A'], cells='all'),
        'strata': dict(engine='strata', runs=['off', 'A', 'B'], cells='all'),
    }
    for batch in (512, 2048):
        for bud in ('0', 'adaptive', '256'):
            a[f'localai-b{batch}-bud{bud}'] = dict(engine='localai', runs=['A'], cells='prefill')
    return a


def arm_selects(arm_spec, cell, run):
    kind = arm_spec['cells']
    cid = cell.get('base', cell['id'])
    longctx = cell['family'] == 'longctx'
    if run == 'off':
        return cid in OFF_CELLS or longctx
    if kind == 'all':
        return True
    if kind == 'core':
        return cid in CORE_CELLS or longctx
    if kind == 'prefill':
        return cid in PREFILL_CELLS or longctx
    if kind == 'paging':
        return cid in CORE_CELLS or cid in CAPACITY_ONLY or longctx
    return False


# ---- validity -------------------------------------------------------------

def judge(engine, arm, run, cell, ctx, cap, pool_for_cell, slots_for_cell):
    """Return (status, reasons, flags). status: planned | not supported | invalid."""
    reasons, flags, status = [], [], 'planned'
    def bad(kind, why):
        nonlocal status
        # an engine limit ('not supported') is reported before a design reason ('invalid')
        if kind == 'not supported' or status == 'planned':
            status = kind
        reasons.append(why)
    if cell.get('ctx_only') and cell['ctx_only'] != ctx:
        bad('invalid', 'long-prompt cell belongs to another context')
    if cell['in_tokens'] and cell['out_tokens'] and cell['in_tokens'] + cell['out_tokens'] > ctx:
        bad('invalid', f"prompt {cell['in_tokens']} + output {cell['out_tokens']} exceeds context {ctx}")
    if cell['slots_needed'] > cap['slots']:
        bad('not supported', f"needs {cell['slots_needed']} slots, {engine} fits {cap['slots']} at {ctx}")
    if cell['pool_class'] == 'pressure':
        if engine in ('ollama', 'strata'):
            bad('not supported', 'pool cannot be set apart from context x slots')
    if run == 'B' and engine == 'strata':
        bad('not supported', 'DFlash2 needs a Strata DFlash2 pack (tools/dflash2_pack.py); the GGUF drafter flag is ignored by 0.1.77 (probe: INFO stays spec=mtp)')
    if run == 'B' and engine in ('ollama',):
        bad('not supported', 'no DFlash2 path in this engine')
    if engine == 'ollama':
        flags.append('no ignore_eos: output may stop before the cap')
        if cell['family'] == 'prefix':
            flags.append('no cache switch: fresh server per cell')
    if engine == 'strata':
        multi = (cell['n_requests'] or 2) > 1
        if cell['arrival'] == 'staggered' or cell['incumbents'] or cell['prime'] or cell['probe']:
            bad('not supported', 'native batch protocol: simultaneous release only, no incumbents, prime or probe')
        if (cell['n_requests'] or 99) > cap['slots']:
            bad('not supported', f"{cell['n_requests']} requests exceed {cap['slots']} sessions (no queue)")
        if run in ('A', 'B') and multi:
            bad('invalid', 'drafting runs only for a single GEN stream, not under BGEN')
        if run == 'B':
            flags.append('optional: DFlash2 path in this engine is untested')
        flags.append('native interface: counts only, not comparable by speed with HTTP engines')
    if run == 'B' and engine in ('stock', 'localai'):
        flags.append('drafter first launch untested')
    if cell['comparable'] == 'capacity-only':
        flags.append('capacity-only')
    return status, reasons, flags


def build_plan(base_cells, slots_cfg, contexts, reps=3, engines=None):
    catalog = build_catalog(base_cells, contexts, slots_cfg)
    arms = arms_table()
    rows = []
    for ctx in contexts:
        for arm, aspec in arms.items():
            engine = aspec['engine']
            if engines and engine not in engines:
                continue
            cap = capacity(slots_cfg, engine, ctx)
            for run in aspec['runs']:
                if ctx >= C1M and run not in M1_ARMS.get(arm, ()):
                    continue
                for cell in catalog:
                    if ctx >= C1M and cell['id'] not in M1_CELLS:
                        continue
                    if cell.get('superseded') or not arm_selects(aspec, cell, run):
                        continue
                    if cell.get('ctx_only') and cell['ctx_only'] != ctx:
                        continue
                    if cell['pool_class'] == 'pressure':
                        pool = cell['pool_base']
                        slots = cell['slots_needed']
                    else:
                        pool, slots = cap['pool_tokens'], cap['slots']
                    status, reasons, flags = judge(engine, arm, run, cell, ctx, cap, pool, slots)
                    key = f'{arm}|{run}|{ctx}|s{slots}|p{pool}'
                    if cell['fresh_server']:
                        key += '|' + cell['id']
                    for rep in range(1 if ctx >= C1M else reps):
                        rows.append(dict(
                            id=f"{arm}/{run}/c{ctx // 1024}k/r{rep}/{cell['id']}", engine=engine, arm=arm, run=run,
                            ctx=ctx, rep=rep, cell=cell['id'], family=cell['family'], status=status,
                            valid=status == 'planned', reasons=reasons, flags=flags,
                            comparable=cell['comparable'], slots=slots, slots_needed=cell['slots_needed'],
                            fixed_slots=cell['pool_class'] == 'pressure', pool_tokens=pool,
                            server_key=key, fresh_server=cell['fresh_server'], order=cell['order'],
                            optional=engine == 'strata' and run == 'B', scaled=cell.get('scaled'), subsets=[]))
    mark_subsets(rows)
    return dict(version=1, contexts=contexts, reps=reps,
                capacity={e: {str(c): capacity(slots_cfg, e, c) for c in contexts}
                          for e in ('stock', 'localai', 'ollama', 'strata')},
                cells=catalog, arms=arms, rows=rows, summary=summarize(rows))


def mark_subsets(rows):
    small, big = None, None
    ctxs = sorted({r['ctx'] for r in rows})
    first = ctxs[0] if ctxs else None
    for r in rows:
        if not r['valid']:
            continue
        if r['ctx'] >= C1M:
            r['subsets'].append('c1024k')       # own block: not in smoke, reduced or full
            continue
        r['subsets'].append('full')
        if r['rep'] == 0:
            r['subsets'].append('smoke')
        core = r['cell'] in CORE_CELLS or r['family'] == 'longctx'
        if r['ctx'] == first or core:
            r['subsets'].append('reduced')


def summarize(rows):
    out = {'rows': len(rows)}
    for k in ('planned', 'not supported', 'invalid'):
        out[k] = sum(1 for r in rows if r['status'] == k)
    for s in ('smoke', 'reduced', 'full'):
        out['subset_' + s] = sum(1 for r in rows if s in r['subsets'])
    return out


def load_base_cells(path):
    return json.loads(Path(path).read_text())
