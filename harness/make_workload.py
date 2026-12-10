#!/usr/bin/env python3
"""Build a workload directory: the base trace bundle plus the long-prompt cells.

  python3 make_workload.py --base BUNDLE_DIR --out WORKLOAD_DIR --tokenizer SPEC --plan plan.json
                           [--corpus stdlib|FILE|DIR] [--contexts 131072,262144,524288] [--seed 1]

BUNDLE_DIR holds cells.json, counts.json and the trace files of the base cells (the replay bundle).
Prompts are natural text (the corpus: Python standard library docstrings by default, or a text file or directory that
you give, to pin the text across machines), cut to the exact token count of the tokenizer. Only a short unique prefix per
request is random, to defeat prefix caches. The scaled pressure cells (offered KV demand above the pool, see plan.json)
are generated from the plan. The new directory links the base entries, writes one trace per long-prompt cell (one request, the prompt
fills about 76% of the context, 128 output tokens), merges cells.json and counts.json, and writes a
manifest.sha256 of everything it created. The base bundle is never changed.
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bench import cells, tokenizer, traces  # noqa: E402


TURN2 = ' Now list the three main topics of the text above.\n\nTopics:'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--base', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--tokenizer', required=True)
    ap.add_argument('--contexts', default='131072,262144,524288')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--plan', required=True, help='plan.json (for the scaled pressure cells)')
    ap.add_argument('--corpus', default='stdlib')
    a = ap.parse_args(argv)
    base, out = Path(a.base), Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    tk = tokenizer.load(a.tokenizer)
    cj = json.loads((base / 'cells.json').read_text())
    counts = json.loads((base / 'counts.json').read_text())
    for entry in base.iterdir():
        if entry.name not in ('cells.json', 'counts.json') and entry.is_dir():
            try:
                os.symlink(entry.resolve(), out / entry.name)
            except OSError:      # harness fix 2: the NAS share (CIFS) has no symlinks, copy the folder instead
                import shutil
                shutil.copytree(entry, out / entry.name, ignore=shutil.ignore_patterns('__pycache__'))
    (out / 'generated').mkdir()
    plan = json.loads(Path(a.plan).read_text())
    corpus = traces.load_corpus(a.corpus)
    units = traces.corpus_units(corpus)
    created = []
    corpus_sha = hashlib.sha256(corpus.encode()).hexdigest()
    (out / 'generated/corpus.sha256').write_text(f'{corpus_sha}  corpus ({a.corpus}, {len(corpus)} chars)\n')
    created.append('generated/corpus.sha256')
    ctxs = [int(x) for x in a.contexts.split(',')]
    for ctx in ctxs:
        cid, n = cells.long_cell_id(ctx), cells.long_prompt_tokens(ctx)
        big = traces.extend_units(units, 2) if ctx >= cells.C1M else units
        prompt = traces.make_long_prompt(tk, n, big, 0, traces.unique_prefix(f'{cid}-{a.seed}'))
        rel = f'generated/{cid}.jsonl'
        (out / rel).write_text(json.dumps(dict(id=0, t=0, kind='longctx', prompt=prompt, max_tokens=cells.LONG_OUT)) + '\n')
        cj[cid] = dict(slots=1, pool=ctx, trace=rel, ctx_only=ctx)
        counts[rel] = [n]
        created.append(rel)
        print(f'{cid}: {n} prompt tokens, {len(prompt)} chars', flush=True)
        if ctx >= cells.C1M:           # second turn on the same context: the long prompt plus a short question
            p2 = prompt + TURN2
            n2 = tk.count(p2)
            rel2 = 'generated/longctx-turn2.jsonl'
            (out / rel2).write_text(json.dumps(dict(id=0, t=0, kind='longctx', prompt=p2, max_tokens=cells.LONG_OUT)) + '\n')
            cj['longctx-turn2'] = dict(slots=1, pool=ctx, trace=rel2, ctx_only=ctx)
            counts[rel2] = [n2]
            created.append(rel2)
            print(f'longctx-turn2: {n2} prompt tokens (corpus: stdlib, 2 passes with unique document markers)', flush=True)
    for c in plan['cells']:
        sc = c.get('scaled')
        if not sc or c['ctx_only'] >= cells.C1M or c['ctx_only'] not in ctxs:
            continue
        rows = []
        need = sc['prompt_tokens']
        avail = max(1, len(units) - need)
        stride = max(1, avail // sc['n_requests'])
        for i in range(sc['n_requests']):
            prompt = traces.make_long_prompt(tk, sc['prompt_tokens'], units, (i * stride) % avail,
                                             traces.unique_prefix(f"{c['id']}-{a.seed}-{i}"))
            rows.append(dict(id=i, t=0, kind='pressure', prompt=prompt, max_tokens=sc['out_tokens']))
        rel = f"generated/{c['id']}.jsonl"
        (out / rel).write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
        entry = dict(slots=sc['slots'], pool=sc['pool_tokens'], trace=rel, ctx_only=c['ctx_only'], scaled=sc)
        if 'probe' in cj.get(c['base'], {}):
            entry['probe'] = cj[c['base']]['probe']
        cj[c['id']] = entry
        counts[rel] = [sc['prompt_tokens']] * sc['n_requests']
        created.append(rel)
        print(f"{c['id']}: {sc['n_requests']} requests x {sc['prompt_tokens']} tokens", flush=True)
    (out / 'cells.json').write_text(json.dumps(cj, indent=1) + '\n')
    (out / 'counts.json').write_text(json.dumps(counts) + '\n')
    lines = [f'{hashlib.sha256((out / f).read_bytes()).hexdigest()}  {f}' for f in created + ['cells.json', 'counts.json']]
    (out / 'manifest.sha256').write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
