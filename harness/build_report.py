#!/usr/bin/env python3
"""Write suspects.csv, README.md and the reports from the aggregate files (standard library only).

  python3 build_report.py --data DATA_DIR --root REPO_ROOT --status-file STATUS.json

STATUS.json holds the text that changes by hand: {"banner": "...", "phase": "...", "pending": ["..."], "generated": "YYYY-MM-DD HH:MMZ"}.
Everything else comes from the CSV files, so a re-run after new results rewrites all tables.
"""
import argparse
import csv
import sys
import json
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from charts import CAPS, REMEASURE_TEXT, under_remeasurement, unfinished_long_cells  # noqa: E402

ENGINES = [('stock', 'stock llama.cpp'), ('localai', 'LocalAI'), ('ollama', 'Ollama'), ('strata', 'Strata (native)')]
RUNS = [('off', 'no drafting'), ('A', 'MTP'), ('B', 'DFlash2')]
CTX_NAME = {131072: '128k', 262144: '256k', 524288: '512k', 1048576: '1m'}
STREAMS = ['short-P1', 'short-P4', 'short-P8', 'short-P16', 'short-P32']
SOFT = {'ok'}


def load(p):
    p = Path(p)
    if not p.exists():
        return []
    with open(p, newline='') as fh:
        return list(csv.DictReader(fh))


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def series_list(cells):
    have = {(r['engine'], r['run']) for r in cells}
    return [(e, r, f'{en}, {rn}') for e, en in ENGINES for r, rn in RUNS if (e, r) in have]


# ---- suspects -----------------------------------------------------------------

def find_suspects(cells, reps):
    out = []
    for r in cells:
        if r['status'] != 'ok':
            continue
        key = dict(engine=r['engine'], run=r['run'], ctx=r['ctx'], cell=r['cell'])
        if r['family'] == 'short' and (f(r['ttft_p50_ms_med']) or 0) > 5000:
            out.append(dict(key, rule='first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s)',
                            detail=f"TTFT p50 {f(r['ttft_p50_ms_med']) / 1000:.1f} s; end-to-end {f(r['tok_s_med']):.2f} tok/s; decode {1000 / f(r['tpot_p50_ms_med']):.1f} tok/s per stream"))
        elif r['class'] != 'capacity-only' and f(r['completed_total']) is not None and f(r['completed_total']) < f(r['expected_total']):
            out.append(dict(key, rule='requests did not complete',
                            detail=f"{r['completed_total']} of {r['expected_total']} requests completed in a speed cell"))
    return out


def below_cap(reps):
    d = {}
    for r in reps:
        if r['status'] == 'ok' and f(r['completed']) and f(r['at_cap']) is not None and f(r['at_cap']) < f(r['completed']):
            d[(r['engine'], r['run'], r['ctx'], r['cell'])] = f"{int(f(r['completed']) - f(r['at_cap']))} of {r['completed']}"
    return d


# ---- tables -------------------------------------------------------------------

def num(v, nd=1):
    v = f(v)
    return '' if v is None else (f'{v:.{nd}f}' if nd else f'{v:.0f}')


def cell_text(r, metric, sus, bc):
    """One table cell for a cell row `r` (or None) and a metric function."""
    if r is None:
        return '-'
    st = r['status']
    if st != 'ok':
        return {'not supported': 'n/s', 'failed to start': 'failed', 'missing': 'pending', 'invalid': 'invalid'}.get(st, st)
    if under_remeasurement(r, METRIC_NAME.get(metric)):
        return REMEASURE_TEXT
    v = metric(r)
    if v in (None, ''):
        return 'no data'
    key = (r['engine'], r['run'], r['ctx'], r['cell'])
    mark = ('†' if key in sus else '') + ('‡' if key in bc else '')
    return f'{v}{mark}'


UNITS = dict(e2e=('tok/s', 'higher is better'), decode=('tok/s per stream', 'higher is better'), ttft=('ms', 'lower is better'),
             prefill=('prompt tok/s', 'higher is better'), done=('finished/sent', 'higher is better'), gaps=('count', 'lower is better'),
             gaps100=('count', 'lower is better'), gaps400=('count', 'lower is better'), ttft99=('ms', 'lower is better'),
             accept=('accepted/drafted', 'higher keeps more drafts'))


def hdr(m):
    u, d = UNITS[m]
    return f'engine, run ({u}; {d})'


def img(name, k, alt):
    return [f'![{alt}](../charts/{name}-{k}.svg)', '', f'*How to read this: {CAPS[name]}*', '']


def table(cells, ctx, cols, metric, sus, bc, head='engine, run'):
    idx = {(r['engine'], r['run'], r['cell']): r for r in cells if r['ctx'] == str(ctx)}
    ser = series_list([r for r in cells if r['ctx'] == str(ctx)])
    lines = ['| ' + head + ' | ' + ' | '.join(c.replace(f'-c{CTX_NAME[ctx]}', '') for c in cols) + ' |',
             '|---|' + '---:|' * len(cols)]
    for e, run, label in ser:
        row = [cell_text(idx.get((e, run, c)), metric, sus, bc) for c in cols]
        if all(x == '-' for x in row):
            continue
        lines.append(f'| {label} | ' + ' | '.join(row) + ' |')
    return '\n'.join(lines)


M = dict(
    e2e=lambda r: num(r['tok_s_med'], 1),
    decode=lambda r: num(1000 / f(r['tpot_p50_ms_med']), 1) if f(r['tpot_p50_ms_med']) else '',
    ttft=lambda r: num(r['ttft_p50_ms_med'], 0),
    prefill=lambda r: num(r['prefill_tok_s_server_med'], 0),
    done=lambda r: f"{r['completed_total']}/{r['expected_total']}",
    gaps=lambda r: num(r['gaps_gt200_med'], 0),
    gaps100=lambda r: num(r['gaps_gt100_med'], 0),
    gaps400=lambda r: num(r['gaps_gt400_med'], 0),
    ttft99=lambda r: num(r['ttft_p99_ms_med'], 0),
    accept=lambda r: num(r['accept_rate_med'], 3),
)

METRIC_NAME = {fn: name for name, fn in M.items()}

FOOT = ('Key: `-` cell not planned for this run, `n/s` not supported in this run (reason in the table below), `invalid` the plan marks the cell invalid for this engine, `failed` server did not start, `pending` not yet run, `under re-measurement` an earlier figure that current master does not reproduce, '
        '`no data` the metric is not available for this cell. † suspect cell, see [known issues](known-issues.md); the value is shown, not charted. '
        '‡ some requests stopped before the output cap (token count by re-tokenizing the text); the work was not equal.')


def families(cells, ctx):
    names = {r['cell'] for r in cells if r['ctx'] == str(ctx)}
    return names


def order(cells, ctx, prefix_list):
    names = sorted({r['cell'] for r in cells if r['ctx'] == str(ctx)})
    out = []
    for p in prefix_list:
        out += [n for n in names if n.startswith(p) and n not in out]
    return out


def numkey(c):
    import re
    return [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', c)]



def highload(cells, ctx, sus, bc, level='##'):
    """The first section: busy servers and capacity-only cells. Returns markdown lines."""
    rc = [r for r in cells if r['ctx'] == str(ctx)]
    cap = sorted({r['cell'] for r in rc if r['class'] == 'capacity-only'}, key=numkey)
    busy = sorted({r['cell'] for r in rc if r['cell'].startswith('busy-')}, key=numkey)
    k = CTX_NAME[ctx]
    L = [f'{level} High load and paged serving', '',
         'These cells push the server past comfortable load: bursts on a server that is already decoding (`busy-*`), a pool smaller than the offered work (`4k-pressure`, `overload`, `recovery`), and long and short traffic mixed (`mixed-*`, `osteady*`). '
         'Differences between engines are expected here, not in the short cells. In this phase each cell ran once (n=1). Counts are shown as completed requests over offered requests. '
         'Only LocalAI with paging on ran in this phase: the LocalAI paging-off arm was not run, so there is no paging on/off comparison yet.', '']
    if cap:
        L += [f'{level}# Capacity-only cells (counts and latency only, no tok/s)', '',
              'The engines do unequal work here, so no speed is given. TTFT p99 and the number of gaps over 200 ms and 400 ms between streamed chunks are client-side values over the requests that completed.', '']
        for t, m in (('Requests finished out of requests sent (higher is better)', 'done'), ('Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)', 'ttft99'), ('Pauses over 200 ms between streamed chunks (count, lower is better)', 'gaps'), ('Pauses over 400 ms (count, lower is better)', 'gaps400')):
            L += [f'**{t}**', '', table(cells, ctx, cap, M[m], sus, bc, head=hdr(m)), '']
        L += img('capacity', k, 'requests finished under heavy load')
    if busy:
        L += [f'{level}# Bursts on a busy server (half the slots already decoding)', '']
        for t, m in (('Requests finished out of requests sent (higher is better)', 'done'), ('Wait for the first word, median (TTFT p50, ms, lower is better)', 'ttft'), ('Wait for the first word, slowest 1 in 100 (TTFT p99, ms, lower is better)', 'ttft99'), ('Pauses over 200 ms between streamed chunks (count, lower is better)', 'gaps'), ('Pauses over 400 ms (count, lower is better)', 'gaps400')):
            L += [f'**{t}**', '', table(cells, ctx, busy, M[m], sus, bc, head=hdr(m)), '']
    if not cap and not busy:
        L += ['No cell of this kind has a result yet.', '']
    L += ['`failed` and `n/s` entries are cells that did not start or are not supported in that run; the reasons are at the end of this report. Gaps in a cell with unequal work are not comparable between engines.', '']
    return L


def render_context(ctx, cells, reps, ex, servers, sus, bc, st):
    k = CTX_NAME[ctx]
    rc = [r for r in cells if r['ctx'] == str(ctx)]
    L = [f'# Smoke results at {k} context per request', '', f"> **{st['banner']}**", '',
         f"Phase: {st['phase']}. Generated {st['generated']}. Every value is one measurement (n=1). "
         'The tables describe what was measured. They draw no conclusion. See [method](method.md) for the metric definitions and [known issues](known-issues.md) for suspect cells.', '']
    L += highload(cells, ctx, sus, bc)
    L += ['## Headline speed: decode-only next to end-to-end', '', summary_table(cells, ctx, sus, bc), '']
    # status
    L += ['## Run status', '',
          'Cell rows per engine and run: how many finished (`ok`), were not supported, failed to start or are still pending.', '',
          '| engine, run | ok | not supported | failed to start | pending | slots started |', '|---|---:|---:|---:|---:|---|']
    for e, run, label in series_list(rc):
        rr = [r for r in rc if r['engine'] == e and r['run'] == run]
        cnt = defaultdict(int)
        for r in rr:
            cnt[r['status']] += 1
        sl = sorted({s['slots'] for s in servers if s['engine'] == e and s['run'] == run and s['ctx'] == str(ctx) and s['status'] == 'started'}, key=lambda x: int(x))
        L.append(f"| {label} | {cnt['ok']} | {cnt['not supported']} | {cnt['failed to start']} | {cnt['missing']} | {', '.join(sl) or '-'} |")
    L += ['']
    # servers
    sv = [s for s in servers if s['ctx'] == str(ctx)]
    if sv:
        L += ['## Server settings', '', 'One row per started server group. Commands are the effective command lines with paths and ports removed. '
              '`failed attempts` lists slot counts that were tried first and did not start (the harness then tries a smaller count).', '',
              '| engine, run | slots | pool (tokens) | failed attempts | command |', '|---|---:|---:|---|---|']
        seen = set()
        for s in sv:
            key = (s['engine'], s['run'], s['slots'], s['status'], s['failed_attempts'], s['command'])
            if key in seen:
                continue
            seen.add(key)
            lab = dict(ENGINES)[s['engine']] + ', ' + dict(RUNS)[s['run']]
            L.append(f"| {lab} | {s['slots'] or '-'} ({s['status']}) | {s['pool_tokens'] or '-'} | {s['failed_attempts'] or '-'} | `{s['command']}` |")
        L += ['']
    # short
    cols = [c for c in STREAMS if any(r['cell'] == c for r in rc)]
    if cols:
        L += ['## Short requests (128 tokens in, 128 tokens out)', '',
              'Streams = simultaneous requests. Medians are over the requests of the one burst. Strata is a native token-ID interface and Ollama is flagged: see known issues. Values are in the tables, only some are charted.', '']
        for title, m in (('End-to-end output tokens per second (wall time includes the prefill wait)', 'e2e'),
                         ('Decode tokens per second per stream (1000 / median time per output token)', 'decode'),
                         ('Median time to first token (ms)', 'ttft'), ('Drafting acceptance rate (accepted / drafted)', 'accept'),
                         ('Completed / offered requests', 'done')):
            L += [f'### {title}', '', table(cells, ctx, cols, M[m], sus, bc, head=hdr(m)), '']
        if any(r['cell'] in cols and r['status'] == 'ok' for r in rc):
            L += img('throughput', k, 'total text per second') + img('decode', k, 'decode speed per user') + img('ttft', k, 'wait for the first word')
        else:
            L += ['No short-request charts were produced. This snapshot has no completed short-request measurements.', '']
    # long
    unfinished = {cell for c, cell in unfinished_long_cells(rc)}
    cols = [c for c in sorted({r['cell'] for r in rc if r['family'] in ('long', 'longctx') and r['cell'] not in unfinished}, key=lambda c: (f(next((r['prompt_tokens'] for r in rc if r['cell'] == c and f(r['prompt_tokens'])), 0)) or 0))]
    if cols:
        plen = {c: next((r['prompt_tokens'] for r in rc if r['cell'] == c and f(r['prompt_tokens'])), '') for c in cols}
        L += ['## One long request alone (prefill and decode)', '',
              'One request in the server. Prompt tokens: ' + ', '.join(f'{c} = {plen[c] or "?"}' for c in cols) + '. 128 or 256 output tokens.', '']
        for title, m in (('Server-reported prefill speed (prompt tokens per second); single-request cells only', 'prefill'),
                         ('Median time to first token (ms)', 'ttft'),
                         ('Decode tokens per second (1000 / median time per output token)', 'decode'),
                         ('End-to-end output tokens per second (wall time includes the whole prefill)', 'e2e'),
                         ('Drafting acceptance rate', 'accept')):
            L += [f'### {title}', '', table(cells, ctx, cols, M[m], sus, bc, head=hdr(m)), '']
        if any(r['cell'] in cols and r['status'] == 'ok' for r in rc):
            L += img('prefill', k, 'prefill speed')
        else:
            L += ['No prefill chart was produced. This snapshot has no completed long-request measurements.', '']
    # bursts
    for title, pre, intro in (('Bursts on an idle server and on a busy server', ('idle-', 'busy-'), 'idle-P{p}-N{n}: N requests arrive at once on an idle server. busy-: the same on a server where half the slots already decode.'),
                              ('Requests that fit the pool (4K prompts) and prefix cache cells', ('4k-fit', 'prefix-'), '')):
        cols = sorted({r['cell'] for r in rc if r['cell'].startswith(pre)}, key=numkey)
        if not cols:
            continue
        L += [f'## {title}', '', intro, '']
        for t, m in (('Completed / offered requests', 'done'), ('End-to-end output tokens per second', 'e2e'),
                     ('Median time to first token (ms)', 'ttft'), ('Gaps over 200 ms between streamed chunks (count)', 'gaps')):
            L += [f'### {t}', '', table(cells, ctx, cols, M[m], sus, bc, head=hdr(m)), '']
    # not ok list
    bad = defaultdict(list)
    for r in reps:
        if r['ctx'] == str(ctx) and r['status'] in ('not supported', 'failed to start', 'invalid'):
            lab = dict(ENGINES)[r['engine']] + ', ' + dict(RUNS)[r['run']]
            bad[(lab, r['status'], r['reason'].split(' | log tail')[0])].append(r['cell'].replace(f'-c{k}', ''))
    L += ['## Cells not supported or failed to start', '', 'Nothing is hidden: every cell that did not produce a result is here with its reason.', '',
          '| engine, run | status | reason | cells |', '|---|---|---|---|']
    for (lab, s, reason), cs in sorted(bad.items()):
        L.append(f"| {lab} | {s} | {reason or '-'} | {', '.join(sorted(set(cs), key=numkey))} |")
    pend = sorted({(dict(ENGINES)[r['engine']] + ', ' + dict(RUNS)[r['run']]) for r in rc if r['status'] == 'missing'})
    if pend:
        L += ['', f"Still pending at {k}: " + '; '.join(pend) + '.']
    L += ['']
    # exactness
    exc = [e for e in ex if e['ctx'] == str(ctx)]
    if exc:
        L += ['## Text identity of drafting runs against the no-drafting run', '',
              'For each cell, the harness compares the generated text of a drafting run with the no-drafting run of the same engine, request by request (greedy decoding, temperature 0, seed 1). '
              '`exact` cells have identical text for every request. With one rep the repeatability of the no-drafting run is not measured.', '',
              '| engine, run | cells compared | cells exact | requests compared | requests identical |', '|---|---:|---:|---:|---:|']
        g = defaultdict(lambda: [0, 0, 0, 0])
        for e in exc:
            a = g[(e['engine'], e['run'])]
            a[0] += 1
            a[1] += e['verdict'] == 'exact'
            a[2] += int(e['requests'] or 0)
            a[3] += int(e['identical'] or 0)
        for (en, run), a in sorted(g.items()):
            L.append(f"| {dict(ENGINES)[en]}, {dict(RUNS)[run]} | {a[0]} | {a[1]} | {a[2]} | {a[3]} |")
        L += ['']
    L += ['---', FOOT, '']
    return '\n'.join(L)


def status_table(cells):
    ctxs = sorted({int(r['ctx']) for r in cells})
    L = ['| context | engine, run | ok | not supported | failed to start | pending |', '|---|---|---:|---:|---:|---:|']
    for ctx in ctxs:
        for e, run, label in series_list([r for r in cells if int(r['ctx']) == ctx]):
            rr = [r for r in cells if int(r['ctx']) == ctx and r['engine'] == e and r['run'] == run]
            c = defaultdict(int)
            for r in rr:
                c[r['status']] += 1
            L.append(f"| {CTX_NAME[ctx]} | {label} | {c['ok']} | {c['not supported']} | {c['failed to start']} | {c['missing']} |")
    return '\n'.join(L)


SPEED_NOTE = ('Short cells use a list of random words, which is poor for drafting. Decode-only figures at 1 stream (128k, n=1): '
              'stock llama.cpp no drafting 59, MTP 66; LocalAI no drafting 62, MTP 63. On the 4K-prompt cell: stock MTP 108, LocalAI MTP 89, LocalAI DFlash2 73. '
              'Draftable prompts (code, quoted text) will be added in a later phase.')


def summary_table(cells, ctx, sus, bc):
    rc = [r for r in cells if r['ctx'] == str(ctx)]
    idx = {(r['engine'], r['run'], r['cell']): r for r in rc}
    spec = [('short-P1', 'decode', 'short-P1 decode-only (tok/s, higher is better)'), ('short-P1', 'e2e', 'short-P1 end-to-end (tok/s, higher is better; includes the wait for the first token)'),
            ('long-4096', 'decode', 'long-4096 decode-only (tok/s, higher is better)'), ('long-4096', 'e2e', 'long-4096 end-to-end (tok/s, higher is better; includes the 4096-token prefill)')]
    L = ['| engine, run | ' + ' | '.join(t for _, _, t in spec) + ' |', '|---|' + '---:|' * len(spec)]
    for e, run, label in series_list(rc):
        vals = [cell_text(idx.get((e, run, c)), M[m], sus, bc) for c, m, _ in spec]
        if all(v == '-' for v in vals):
            continue
        L.append(f'| {label} | ' + ' | '.join(vals) + ' |')
    L += ['', SPEED_NOTE]
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data', required=True)
    ap.add_argument('--root', required=True)
    ap.add_argument('--status-file', required=True)
    a = ap.parse_args()
    data, root = Path(a.data), Path(a.root)
    st = json.loads(Path(a.status_file).read_text())
    cells, reps, ex = load(data / 'summary-cells.csv'), load(data / 'summary-reps.csv'), load(data / 'exactness.csv')
    servers = load(data / 'servers.csv')
    sus_rows = find_suspects(cells, reps)
    with open(data / 'suspects.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=['engine', 'run', 'ctx', 'cell', 'rule', 'detail'])
        w.writeheader()
        w.writerows(sus_rows)
    sus = {(s['engine'], s['run'], s['ctx'], s['cell']) for s in sus_rows}
    bc = below_cap(reps)
    (root / 'reports').mkdir(exist_ok=True)
    ctxs = sorted({int(r['ctx']) for r in cells})
    for ctx in ctxs:
        (root / 'reports' / f'{CTX_NAME[ctx]}.md').write_text(render_context(ctx, cells, reps, ex, servers, sus, bc, st))
    json.dump(dict(contexts=ctxs, suspects=len(sus_rows), below_cap=len(bc)), open(data / 'build.json', 'w'))
    print(json.dumps(dict(contexts=ctxs, suspects=len(sus_rows), below_cap=len(bc))))
    # pieces for README and known issues are written by the caller with these helpers
    (data / 'status_table.md').write_text(status_table(cells) + '\n')
    for ctx in ctxs:
        (data / f'summary_{CTX_NAME[ctx]}.md').write_text(summary_table(cells, ctx, sus, bc) + '\n')
        (data / f'highload_{CTX_NAME[ctx]}.md').write_text('\n'.join(highload(cells, ctx, sus, bc, '###')) + '\n')


if __name__ == '__main__':
    main()
