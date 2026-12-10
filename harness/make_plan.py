#!/usr/bin/env python3
"""Write plan.json: the cell x engine x arm x run x context x rep matrix with validity flags.

  python3 make_plan.py --out plan.json [--contexts 131072,262144,524288] [--reps 3]
                       [--slots config/slots.json] [--base-cells config/base-cells.json]
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bench import cells  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default='plan.json')
    ap.add_argument('--contexts', default='131072,262144,524288')
    ap.add_argument('--reps', type=int, default=3)
    ap.add_argument('--slots', default=str(HERE / 'config/slots.json'))
    ap.add_argument('--base-cells', default=str(HERE / 'config/base-cells.json'))
    ap.add_argument('--engines', default='', help='comma list; default all')
    a = ap.parse_args(argv)
    contexts = [int(x) for x in a.contexts.split(',')]
    slots_cfg = json.loads(Path(a.slots).read_text())
    for e in slots_cfg['table'].values():
        for c in contexts:
            if str(c) not in e:       # tests may use small contexts: reuse the largest known entry
                e[str(c)] = e[max(e, key=int)]
    plan = cells.build_plan(cells.load_base_cells(a.base_cells), slots_cfg, contexts, a.reps,
                            [x for x in a.engines.split(',') if x] or None)
    Path(a.out).write_text(json.dumps(plan, indent=1) + '\n')
    print(json.dumps(plan['summary']))


if __name__ == '__main__':
    main()
