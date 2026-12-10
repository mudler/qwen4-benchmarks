#!/usr/bin/env python3
"""Raw per-request results to summary CSV files and the exactness gate.

  python3 aggregate.py --plan plan.json --results DIR [--results DIR ...] --out OUTDIR

Reads every <arm>/<cell>/result.json under the results directories (and the record.json files next to it).
Writes in OUTDIR:
  summary_reps.csv   one row per planned row (status, metrics of that rep)
  summary_cells.csv  one row per engine/arm/run/context/cell: median, min and max over reps, comparability label
  exactness.csv      greedy text equality of drafting runs against the baseline run, acceptance rate
Percentiles use linear interpolation. Gaps are the intervals between non-empty stream chunks.
Only the trace phase is scored (warmup, prime, incumbents and probe are ignored).
"""
import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

GAP_LIMITS_MS = (100, 150, 200, 400)
FIELDS = ['plan_id', 'engine', 'arm', 'run', 'ctx', 'rep', 'cell', 'family', 'status', 'reason', 'class', 'slots',
          'pool_tokens', 'interface', 'expected', 'completed', 'at_cap', 'input_mismatch', 'equal_work', 'out_tokens',
          'wall_s', 'tok_s', 'ttft_p50_ms', 'ttft_p99_ms', 'tpot_p50_ms', 'tpot_p99_ms', 'gap_p50_ms', 'gap_p99_ms',
          'gap_max_ms', 'gaps_gt100', 'gaps_gt150', 'gaps_gt200', 'gaps_gt400', 'prefill_tok_s_server',
          'prefill_tok_s_client', 'prompt_tokens', 'accept_rate', 'mem_gpu_mib', 'mem_host_mib', 'mem_rss_mib', 'flags']


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def ms(x):
    return None if x is None else round(x * 1000, 3)


def records_dir(cell_dir):
    for sub in ('phase/trace', 'trace'):
        if (cell_dir / sub).is_dir():
            return cell_dir / sub
    return None


def load_records(cell_dir):
    d = records_dir(cell_dir)
    if not d:
        return []
    out = []
    for f in sorted(d.glob('*/record.json'), key=lambda p: int(p.parent.name)):
        out.append(json.loads(f.read_text()))
    return out


def text_of(rec):
    return ''.join(s for _, s in rec['deltas'])


def rep_metrics(res, cell_dir):
    recs = load_records(cell_dir)
    m = dict(expected=len(recs), completed=0, at_cap=0, input_mismatch=0)
    ok = [r for r in recs if r.get('outcome') == 'ok']
    m['completed'] = len(ok)
    m['at_cap'] = sum(1 for r in ok if r.get('output_tokens') == r.get('max_tokens'))
    m['input_mismatch'] = sum(1 for r in recs if r.get('serving_input_count') == 'mismatch')
    m['out_tokens'] = sum(r['output_tokens'] for r in ok)
    summ = {}
    sp = cell_dir / 'summary.json'
    if sp.exists():
        summ = json.loads(sp.read_text()).get('phases', {}).get('trace', {})
    m['wall_s'] = summ.get('wall_s')
    m['tok_s'] = summ.get('successful_tokens_per_s')
    ttft = [r['ttft_s'] for r in ok if r.get('ttft_s') is not None]
    tpot = [r['interval_tpot_s'] for r in ok if r.get('interval_tpot_s') is not None]
    gaps = []
    for r in ok:
        ts = [t for t, _ in r['deltas']]
        gaps += [b - a for a, b in zip(ts, ts[1:])]
    m.update(ttft_p50_ms=ms(pct(ttft, .5)), ttft_p99_ms=ms(pct(ttft, .99)), tpot_p50_ms=ms(pct(tpot, .5)),
             tpot_p99_ms=ms(pct(tpot, .99)), gap_p50_ms=ms(pct(gaps, .5)), gap_p99_ms=ms(pct(gaps, .99)),
             gap_max_ms=ms(max(gaps)) if gaps else None)
    for lim in GAP_LIMITS_MS:
        m[f'gaps_gt{lim}'] = sum(1 for g in gaps if g * 1000 > lim) if ok else None
    ins = [r.get('expected_input_tokens') for r in ok if r.get('expected_input_tokens')]
    m['prompt_tokens'] = max(ins) if ins else None
    # prefill speed: server line of the largest prompt, and the client view (prompt tokens over TTFT, one request only)
    sp_list = [x for x in res.get('server_prefill', []) if x['ms'] > 0]
    big = max(sp_list, key=lambda x: x['tokens']) if sp_list else None
    m['prefill_tok_s_server'] = round(big['tokens'] / big['ms'] * 1000, 2) if big else None
    if not big and res.get('interface') == 'native':
        n = [r.get('native', {}) for r in ok]
        n = [x for x in n if x.get('prefill_ms')]
        if n:
            m['prefill_tok_s_server'] = round(max(x['n_prompt'] / x['prefill_ms'] * 1000 for x in n), 2)
    m['prefill_tok_s_client'] = round(ins[0] / ttft[0], 2) if len(ok) == 1 and ins and ttft else None
    drafted = sum((r.get('timings') or {}).get('draft_n', 0) or 0 for r in ok)
    accepted = sum((r.get('timings') or {}).get('draft_n_accepted', 0) or 0 for r in ok)
    log = res.get('spec_log') or {}
    m['accept_rate'] = round(accepted / drafted, 4) if drafted else (round(log['rate'], 4) if log.get('rate') is not None else None)
    mem = res.get('memory') or {}
    m.update(mem_gpu_mib=mem.get('gpu_used_mib'), mem_host_mib=mem.get('host_used_mib'), mem_rss_mib=mem.get('proc_rss_mib'))
    m['equal_work'] = bool(ok) and len(ok) == len(recs) and m['at_cap'] == len(ok) and m['input_mismatch'] == 0
    return m


def load_results(dirs):
    found = {}
    for d in dirs:
        for f in Path(d).rglob('result.json'):
            res = json.loads(f.read_text())
            if 'plan_id' in res:
                found[res['plan_id']] = (res, f.parent)
    return found


def build_rep_rows(plan, results, subset=''):
    rows = []
    for pr in plan['rows']:
        if subset and pr['status'] == 'planned' and subset not in pr['subsets']:
            continue
        row = {k: '' for k in FIELDS}
        row.update(plan_id=pr['id'], engine=pr['engine'], arm=pr['arm'], run=pr['run'], ctx=pr['ctx'], rep=pr['rep'],
                   cell=pr['cell'], family=pr['family'], slots=pr['slots'], pool_tokens=pr['pool_tokens'],
                   flags='; '.join(pr['flags']))
        row['class'] = pr['comparable']
        hit = results.get(pr['id'])
        if pr['status'] != 'planned':
            row.update(status=pr['status'], reason='; '.join(pr['reasons']))
        elif not hit:
            row.update(status='missing', reason='no result file')
        else:
            res, cell_dir = hit
            row.update(status=res['status'], reason=res.get('reason') or '', interface=res.get('interface', ''),
                       slots=res.get('slots', pr['slots']), pool_tokens=res.get('pool_tokens', pr['pool_tokens']))
            if res['status'] == 'failed to start' and res.get('log_tail'):
                row['reason'] = (row['reason'] + ' | log tail: ' + res['log_tail'][-300:]).replace('\n', ' / ')
            if res['status'] in ('ok', 'error'):
                row.update(rep_metrics(res, cell_dir))
        rows.append(row)
    return rows


NUMERIC = ['tok_s', 'wall_s', 'ttft_p50_ms', 'ttft_p99_ms', 'tpot_p50_ms', 'tpot_p99_ms', 'gap_p50_ms', 'gap_p99_ms',
           'gap_max_ms', 'gaps_gt100', 'gaps_gt150', 'gaps_gt200', 'gaps_gt400', 'prefill_tok_s_server',
           'prefill_tok_s_client', 'accept_rate', 'mem_gpu_mib', 'mem_host_mib', 'mem_rss_mib', 'out_tokens']
CELL_FIELDS = ['engine', 'arm', 'run', 'ctx', 'cell', 'family', 'class', 'status', 'reason', 'interface', 'slots', 'n_reps',
               'completed_total', 'expected_total', 'equal_work', 'compare_label', 'prompt_tokens'] + \
              [f'{n}_{s}' for n in NUMERIC for s in ('med', 'min', 'max')]


def num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def build_cell_rows(rep_rows):
    groups = defaultdict(list)
    for r in rep_rows:
        groups[(r['engine'], r['arm'], r['run'], r['ctx'], r['cell'])].append(r)
    out = []
    for (engine, arm, run, ctx, cell), rs in groups.items():
        ran = [r for r in rs if r['status'] == 'ok']
        row = {k: '' for k in CELL_FIELDS}
        row.update(engine=engine, arm=arm, run=run, ctx=ctx, cell=cell, family=rs[0]['family'], **{'class': rs[0]['class']},
                   interface=ran[0]['interface'] if ran else rs[0]['interface'], slots=rs[0]['slots'], n_reps=len(ran))
        if ran:
            row['status'] = 'ok'
            row['completed_total'] = sum(r['completed'] for r in ran)
            row['expected_total'] = sum(r['expected'] for r in ran)
            row['equal_work'] = all(r['equal_work'] for r in ran)
            row['prompt_tokens'] = ran[0]['prompt_tokens']
            for n in NUMERIC:
                v = [num(r[n]) for r in ran if num(r[n]) is not None]
                if v:
                    row[f'{n}_med'], row[f'{n}_min'], row[f'{n}_max'] = statistics.median(v), min(v), max(v)
        else:
            statuses = sorted({r['status'] for r in rs})
            row['status'] = statuses[0] if len(statuses) == 1 else '/'.join(statuses)
            row['reason'] = rs[0]['reason']
        out.append(row)
    label_comparability(out)
    return out


def label_comparability(rows):
    """Within one cell, context and run, speed is comparable only if every compared arm did equal work."""
    by = defaultdict(list)
    for r in rows:
        by[(r['cell'], r['ctx'], r['run'])].append(r)
    for rs in by.values():
        ran = [r for r in rs if r['status'] == 'ok']
        http = [r for r in ran if r['interface'] != 'native']
        for r in rs:
            if r['status'] != 'ok':
                r['compare_label'] = r['status']
            elif r['class'] == 'capacity-only':
                r['compare_label'] = 'capacity-only'
            elif r['interface'] == 'native':
                r['compare_label'] = 'native interface: counts only'
            elif not r['equal_work']:
                r['compare_label'] = 'unequal work'
            elif len({(x['engine']) for x in http}) < 2:
                r['compare_label'] = 'single engine'
            elif all(x['equal_work'] for x in http):
                r['compare_label'] = 'comparable'
            else:
                r['compare_label'] = 'unequal work in the group'


def write_csv(path, fields, rows):
    with open(path, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


# ---- exactness gate -----------------------------------------------------------

EX_FIELDS = ['engine', 'arm', 'run', 'ctx', 'cell', 'rep', 'baseline_arm', 'requests', 'identical', 'first_diff_char',
             'verdict', 'baseline_stable', 'accept_rate']


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def exactness(plan, results):
    by_id = {r['id']: r for r in plan['rows']}
    index = {}
    for pid, (res, d) in results.items():
        pr = by_id.get(pid)
        if pr and res.get('status') == 'ok':
            index[(pr['engine'], pr['arm'], pr['run'], pr['ctx'], pr['cell'], pr['rep'])] = (res, d)
    texts = {}

    def get_texts(key):
        if key not in texts:
            texts[key] = {r['id']: text_of(r) for r in load_records(index[key][1]) if r.get('outcome') == 'ok'}
        return texts[key]
    rows = []
    for (engine, arm, run, ctx, cell, rep), (res, d) in sorted(index.items()):
        if run == 'off':
            continue
        base = next((k for k in [(engine, arm, 'off', ctx, cell, rep)] + [(engine, a, 'off', ctx, cell, rep) for a in
                                                                          sorted({x[1] for x in index if x[0] == engine and x[2] == 'off'})]
                     if k in index), None)
        if not base:
            continue
        mine, ref = get_texts((engine, arm, run, ctx, cell, rep)), get_texts(base)
        common = sorted(set(mine) & set(ref))
        diffs = [first_diff(ref[i], mine[i]) for i in common]
        same = sum(1 for x in diffs if x is None)
        other = [(engine, base[1], 'off', ctx, cell, r) for r in range(10) if r != rep and (engine, base[1], 'off', ctx, cell, r) in index]
        stable = ''
        if other:
            o = get_texts(other[0])
            stable = all(o.get(i) == ref[i] for i in common if i in o)
        recs = load_records(d)
        drafted = sum((r.get('timings') or {}).get('draft_n', 0) or 0 for r in recs)
        accepted = sum((r.get('timings') or {}).get('draft_n_accepted', 0) or 0 for r in recs)
        rate = round(accepted / drafted, 4) if drafted else ((res.get('spec_log') or {}).get('rate'))
        first = min((x for x in diffs if x is not None), default=None)
        rows.append(dict(engine=engine, arm=arm, run=run, ctx=ctx, cell=cell, rep=rep, baseline_arm=base[1],
                         requests=len(common), identical=same, first_diff_char=first,
                         verdict='exact' if common and same == len(common) else ('no requests' if not common else 'diverged'),
                         baseline_stable=stable, accept_rate=rate))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--plan', required=True)
    ap.add_argument('--results', action='append', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--subset', default='', choices=['', 'smoke', 'reduced', 'full'],
                    help='only plan rows of this subset (default: all rows)')
    a = ap.parse_args(argv)
    plan = json.loads(Path(a.plan).read_text())
    results = load_results(a.results)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    reps = build_rep_rows(plan, results, a.subset)
    cells = build_cell_rows(reps)
    write_csv(out / 'summary_reps.csv', FIELDS, reps)
    write_csv(out / 'summary_cells.csv', CELL_FIELDS, cells)
    ex = exactness(plan, results)
    write_csv(out / 'exactness.csv', EX_FIELDS, ex)
    counts = defaultdict(int)
    for r in reps:
        counts[r['status']] += 1
    print(json.dumps(dict(rows=len(reps), cells=len(cells), exactness=len(ex), status=dict(counts))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
