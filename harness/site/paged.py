"""Paged serving page: 35 workloads, who handled each, and how it went.

Everything is rendered as static HTML from the audited CSVs in data/paged/.
Rules enforced here, and checked in test_paged.py:
- A speed number appears only for a case that passed every check on all three HTTP configurations.
- A case with repeats shows the three-run median only if all three runs passed. Otherwise it shows
  the first run and says that a repeat failed a check.
- A request counts as reaching full length when its stream ended normally with at least 90 percent
  of the requested output tokens. Stopped short, cut off, and refused requests are counted apart.
- A scenario that an engine did not run shows "Not run", never zero.
"""
import csv
import json
from collections import Counter, defaultdict
from html import escape
from math import ceil
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data/paged'
CASES = json.loads((ROOT / 'harness/config/base-cells.json').read_text())
ARMS = ('stock', 'localai-on', 'localai-off', 'ollama', 'strata')
ARM_NAMES = {'stock': 'llama.cpp', 'localai-on': 'LocalAI, paged', 'localai-off': 'LocalAI, unpaged',
             'ollama': 'Ollama', 'strata': 'Strata'}
ARM_SHORT = {'stock': 'llama.cpp', 'localai-on': 'Paged', 'localai-off': 'Unpaged',
             'ollama': 'Ollama', 'strata': 'Strata'}
ARM_CLASS = {'stock': 'e-stock', 'localai-on': 'e-localai', 'localai-off': 'e-localai pgoff',
             'ollama': 'e-ollama', 'strata': 'e-strata'}
THREE = ('stock', 'localai-on', 'localai-off')
FULL_SHARE = 0.9
COMMON = 'https://github.com/mudler/qwen4-benchmarks/blob/main/'

# group id, title, one-line stress, cases (in display order)
GROUPS = (
    ('short', 'Many short requests',
     'Short prompts, 128 tokens in and out. Stresses scheduling and first-token time: alone, in bursts on an idle server, and in bursts while 8 or 16 long streams already decode.',
     ('short-P1', 'short-P4', 'short-P8', 'short-P16', 'short-P32',
      'idle-P16-N16', 'idle-P16-N32', 'idle-P16-N64', 'idle-P32-N32', 'idle-P32-N64', 'idle-P32-N128',
      'busy-P16-N16', 'busy-P16-N32', 'busy-P16-N64', 'busy-P32-N32', 'busy-P32-N64', 'busy-P32-N128')),
    ('prefix', 'Long shared prefix',
     'Sixteen requests with a 512-token prefix, shared or unique, cold or already cached. Stresses prompt reuse.',
     ('prefix-shared-cold', 'prefix-shared-warm', 'prefix-unique-cold', 'prefix-unique-warm')),
    ('mixed', 'Mixed long and short',
     'Chat-sized requests arriving over time, with and without one very long prompt. Stresses fairness between long and short work.',
     ('mixed-original', 'mixed-32k', 'osteady8', 'osteady16')),
    ('crowd', 'High concurrency and overload',
     'Many 4,096-token or longer prompts at once, sized to fit or to overflow the memory pool. Stresses admission, preemption and recovery.',
     ('4k-fit-P16', '4k-fit-P32', '4k-pressure-P32', 'overload-100k', 'recovery-16k')),
    ('long', 'Long context, slot-limited',
     'One request alone with a 4,096 to 65,536-token prompt in a single slot. Stresses prompt reading and first-token time.',
     ('4k-fit-P1', 'long-4096', 'long-16384', 'long-32768', 'long-65536')),
)
DESCRIPTIONS = {
    'short-P1': '1 request, 1 slot',
    'short-P4': '4 requests at once, 4 slots',
    'short-P8': '8 requests at once, 8 slots',
    'short-P16': '16 requests at once, 16 slots',
    'short-P32': '32 requests at once, 32 slots',
    '4k-fit-P1': 'one 4,096-token prompt, 1 slot',
    '4k-fit-P16': '16 prompts of 4,096 tokens, pool fits them',
    '4k-fit-P32': '32 prompts of 4,096 tokens, pool fits them',
    '4k-pressure-P32': '32 prompts of 4,096 tokens in a 100,000-token pool',
    'overload-100k': '32 prompts of about 6,000 words, 1,024 tokens out each, 100,000-token pool',
    'recovery-16k': '16 long prompts in a 16,384-token pool, then one probe request',
    'mixed-original': '9 chat requests over 3 s, one with a very long prompt',
    'mixed-32k': 'the same 9 requests, the long prompt is 32,768 tokens',
    'osteady8': '32 chat requests over about 23 s, 8 slots',
    'osteady16': '64 chat requests over about 21 s, 16 slots',
    'long-4096': 'one 4,096-token prompt, 1 slot, 100,000-token pool',
    'long-16384': 'one 16,384-token prompt, 1 slot',
    'long-32768': 'one 32,768-token prompt, 1 slot',
    'long-65536': 'one 65,536-token prompt, 1 slot',
    'prefix-shared-cold': '16 requests, one shared 512-token prefix, first use',
    'prefix-shared-warm': 'the same, prefix cached beforehand',
    'prefix-unique-cold': '16 requests, 16 different prefixes, first use',
    'prefix-unique-warm': 'the same, prefixes cached beforehand',
}
CARDS = (
    ('gb10', 'GB10'), ('rtx5090', 'RTX 5090'), ('pro6000', 'RTX PRO 6000'), ('thor', 'Thor'),
)
BUILDS = {
    'gb10': dict(
        localai=('f68b93e7', 'https://github.com/mudler/LocalAI/commit/f68b93e738562f4f1066dde478330786b71ad1fb'),
        llama=('e571a692', 'https://github.com/ggml-org/llama.cpp/commit/e571a692a21a9588bbd591c1f730f77cb2d8e963'),
        files=('gb10.csv', 'gb10-requests.csv'), runs='1 run per case'),
    'rtx5090': dict(
        localai=('077f2948', 'https://github.com/mudler/LocalAI/tree/077f2948f49dbb8d9f506fdbba3e684d7332f082/backend/cpp/llama-cpp/patches'),
        llama=('87fc32a5', 'https://github.com/ggml-org/llama.cpp/commit/87fc32a540247fdf74e0f34ed534b6790ed2501b'),
        files=('rtx5090.csv', 'rtx5090-requests.csv'), runs='1 run per case, 3 runs for 7 cases'),
}
NUMBERS = ('tok_s', 'ttft_ms', 'gap_p99_ms', 'prefill_tok_s')


def read(name):
    with (DATA / name).open() as source:
        return list(csv.DictReader(source))


def quantile(values, q):
    values = sorted(values)
    return values[ceil(q * len(values)) - 1]


def f1(x):
    return f'{x:,.1f}'


def fms(x):
    return f'{x:,.0f}' if x >= 100 else f'{x:,.1f}'


class Model:
    """Per card, per drafting mode, per case, per engine: outcomes and verified speed."""

    def __init__(self):
        self.cells = {}
        for card in BUILDS:
            rows = read(BUILDS[card]['files'][0])
            requests = read(BUILDS[card]['files'][1])
            extra = read('rtx5090-repeats.csv') if card == 'rtx5090' else []
            self.add(card, rows, requests, extra)

    def add(self, card, rows, requests, extra):
        trace = defaultdict(list)
        for r in requests:
            if r['phase'] == 'trace' and r['rep'] == '0':
                trace[(r['draft'], r['cell'], r['arm'])].append(r)
        series = defaultdict(list)
        for r in rows + extra:
            series[(r['draft'], r['cell'], r['arm'])].append(r)
        for row in rows:
            key = (row['draft'], row['cell'], row['arm'])
            reqs = trace[key]
            count = Counter()
            for r in reqs:
                outcome = r['outcome']
                if outcome == 'ok':
                    short = int(r['max_output']) - int(r['output'] or 0)
                    outcome = 'full' if short <= (1 - FULL_SHARE) * int(r['max_output']) else 'short'
                count[outcome] += 1
            cell = dict(card=card, draft=row['draft'], case=row['cell'], arm=row['arm'],
                        expected=int(row['expected']), full=count['full'], short=count['short'],
                        partial=count['partial'], refused=count['reject'] + count['error'],
                        rejected=count['reject'], errored=count['error'],
                        label=row['label'], reason=row['reason'], speed=None, runs=1, note='')
            if sum(count.values()) != cell['expected']:
                raise ValueError(f'Request records do not match {key}')
            if row['label'] == 'matched':
                cell['speed'] = self.first(row, reqs)
            group = series[key]
            if len(group) == 3:  # the first sweep plus two repeats
                if all(r['label'] == 'matched' for r in group):
                    cell['speed'] = self.median(group)
                    cell['runs'] = 3
                    cell['first'] = self.first(row, reqs)
                elif cell['speed']:
                    cell['note'] = 'repeat failed a check'
            self.cells.setdefault(card, {}).setdefault(row['draft'], {}).setdefault(row['cell'], {})[row['arm']] = cell

    @staticmethod
    def first(row, reqs):
        ttft = [float(r['ttft_ms']) for r in reqs if r['ttft_ms']]
        speed = {k: float(row[k]) for k in NUMBERS if row[k] and not (k == 'gap_p99_ms' and int(row['gaps']) < 1000)}
        if len(ttft) > 1:
            speed['ttft_p99'] = quantile(ttft, .99)
        speed['n'] = len(reqs)
        return speed

    @staticmethod
    def median(group):
        speed = {}
        for k in ('tok_s', 'ttft_ms', 'prefill_tok_s'):
            values = [float(r[k]) for r in group if r[k]]
            if len(values) == 3:
                speed[k] = median(values)
            if k in ('tok_s', 'ttft_ms') and len(values) == 3:
                speed[k + '_range'] = (min(values), max(values))
        speed['n'] = 1
        return speed

    def get(self, card, draft, case, arm):
        return self.cells.get(card, {}).get(draft, {}).get(case, {}).get(arm)

    def arms(self, card, draft):
        found = {a for cases in self.cells.get(card, {}).get(draft, {}).values() for a in cases}
        return [a for a in ARMS if a in found]

    def matched_all(self, card, draft):
        return [c for c, arms in self.cells[card][draft].items()
                if all(arms[a]['label'] == 'matched' for a in THREE)]


MODEL = Model()


# Cells ------------------------------------------------------------------
def status(cell):
    if cell['full'] == cell['expected']:
        return 'all', '●', 'all reached full length'
    if cell['full'] == 0:
        return 'zero', '○', 'none reached full length'
    return 'some', '◐', 'some reached full length'


def speed_line(cell):
    s = cell['speed']
    if not s:
        return ''
    parts = []
    if 'tok_s' in s:
        parts.append(f'<span class="n">{f1(s["tok_s"])}</span> tok/s')
    if 'ttft_ms' in s:
        text = f'<span class="n">{fms(s["ttft_ms"])}</span>'
        if 'ttft_p99' in s:
            text += f'/<span class="n">{fms(s["ttft_p99"])}</span>'
        parts.append(f'first token {text} ms')
    if cell['runs'] == 3:
        parts.append('3 runs')
    elif cell['note']:
        parts.append('1 run, ' + cell['note'])
    return '<small>' + ' · '.join(parts) + '</small>'


def issue_line(cell):
    bits = []
    if cell['short']:
        bits.append(f'{cell["short"]} stopped short')
    if cell['partial']:
        bits.append(f'{cell["partial"]} cut off')
    if cell['refused']:
        bits.append(f'{cell["refused"]} refused or failed')
    return ', '.join(bits)


def matrix_cell(card, draft, case, arm):
    cell = MODEL.get(card, draft, case, arm)
    if cell is None:
        return '<td class="cell none"><span class="nr">Not run</span></td>'
    kind, mark, words = status(cell)
    detail = speed_line(cell)
    if not detail:
        issue = issue_line(cell)
        detail = f'<small>{"speed not verified" + (" · " + issue if issue else "")}</small>'
    elif cell['full'] < cell['expected']:
        detail = detail[:-8] + f' · {issue_line(cell)}</small>'
    build = BUILDS[card]
    title = (f'{dict(CARDS)[card]} · {ARM_NAMES[arm]} · {case} · {words} · '
             f'LocalAI {build["localai"][0]}, llama.cpp {build["llama"][0]} · '
             f'{cell["runs"]} run{"s" if cell["runs"] > 1 else ""}')
    return (f'<td class="cell s-{kind}" title="{escape(title)}" data-full="{cell["full"]}" data-expected="{cell["expected"]}">'
            f'<span class="mk" aria-hidden="true">{mark}</span><b class="c">{cell["full"]}/{cell["expected"]}</b>'
            f'<span class="sr"> {words}</span>{detail}</td>')


def describe(case):
    if case in DESCRIPTIONS:
        return DESCRIPTIONS[case]
    kind, _, rest = case.partition('-')
    slots_part, count_part = rest.split('-')
    n, slots = int(count_part[1:]), int(slots_part[1:])
    if kind == 'idle':
        return f'{n} short requests at once, {slots} slots, server idle'
    return f'{n} short requests at once, {slots} slots, {slots // 2} long streams already decoding'


def matrix(card, draft, arms):
    head = ''.join(f'<th scope="col" class="{ARM_CLASS[a]} eh">{ARM_NAMES[a]}</th>' for a in arms)
    body = []
    span = len(arms) + 1
    for gid, title, stress, cases in GROUPS:
        body.append(f'<tr class="grow"><th scope="colgroup" colspan="{span}"><b>{title}</b>'
                    f'<span>{len(cases)} scenarios · {stress}</span></th></tr>')
        for case in cases:
            cells = ''.join(matrix_cell(card, draft, case, a) for a in arms)
            body.append(f'<tr><th scope="row"><code>{case}</code><small>{describe(case)}</small></th>{cells}</tr>')
    return ('<div class="scroll matrix" tabindex="0" role="region" aria-label="Scenario matrix, scrolls sideways">'
            f'<table><thead><tr><th scope="col">Scenario</th>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


# Charts -----------------------------------------------------------------
def bar(arm, width, text, off):
    cls = f'row {ARM_CLASS[arm]}' + (' off' if off else '')
    return (f'<div class="{cls}"><span class="m">{ARM_SHORT[arm]}</span>'
            f'<span class="track"><i style="width:{max(width, .8):.2f}%"></i></span><span class="v">{text}</span></div>')


def nobar(arm, text):
    return (f'<div class="row {ARM_CLASS[arm]}"><span class="m">{ARM_SHORT[arm]}</span>'
            f'<span class="track"></span><span class="v none">{text}</span></div>')


def reason(cell):
    if cell is None:
        return 'Not run'
    return 'Not verified'


def speed_chart(card, draft, key, title, unit, cases, metric, higher, labels):
    values = [c['speed'][metric] for case in cases for a in THREE
              if (c := MODEL.get(card, draft, case, a)) and c['speed'] and metric in c['speed']]
    if not values:
        return '', ''
    top = max(values)
    groups, rows = [], []
    for case in cases:
        bars = []
        for a in THREE:
            c = MODEL.get(card, draft, case, a)
            if c and c['speed'] and metric in c['speed']:
                v = c['speed'][metric]
                text = f'<span class="n">{fms(v) if metric == "ttft_ms" else f1(v)}</span>'
                rng = c['speed'].get(metric + '_range')
                if c['runs'] == 3 and rng:
                    text += f'<small> ({fms(rng[0])} to {fms(rng[1])})</small>' if metric == 'ttft_ms' else f'<small> ({f1(rng[0])} to {f1(rng[1])})</small>'
                note = '3 runs' if c['runs'] == 3 else ('1 run, a repeat failed a check' if c['note'] else '1 run')
                bars.append(bar(a, 100 * v / top, text, draft == 'none'))
                rows.append((labels[case], ARM_NAMES[a], v, note, rng))
            else:
                bars.append(nobar(a, reason(c)))
                rows.append((labels[case], ARM_NAMES[a], None, 'counts only, speed not verified', None))
        groups.append(f'<div class="grp"><div class="gn">{labels[case]}<small>{escape(case)}</small></div><div class="rows">{"".join(bars)}</div></div>')
    direction = 'higher is better' if higher else 'lower is better'
    unit_text = f'{unit} · {direction}'
    figure = (f'<figure class="chart" id="{card}-{draft}-{key}"><figcaption><h4>{title}</h4><span>{unit_text}</span></figcaption>'
              f'{"".join(groups)}</figure>')
    body = []
    for label, arm, v, note, rng in rows:
        shown = 'Not verified' if v is None else (fms(v) if metric == 'ttft_ms' else f1(v))
        low = '' if not rng else f'{fms(rng[0]) if metric == "ttft_ms" else f1(rng[0])} to {fms(rng[1]) if metric == "ttft_ms" else f1(rng[1])}'
        number = f'<span class="n">{shown}</span>' if v is not None else shown
        body.append(f'<tr><th scope="row">{label}</th><td>{arm}</td><td>{number}</td><td>{low or "—"}</td><td>{note}</td></tr>')
    table = ('<details class="tableview"><summary>Show this chart as a table</summary>'
             '<div class="scroll" tabindex="0" role="region" aria-label="Chart data">'
             f'<table><thead><tr><th scope="col">Scenario</th><th scope="col">Engine</th><th scope="col">{unit}</th>'
             '<th scope="col">Range over runs</th><th scope="col">Runs</th></tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div></details>')
    return figure, table


def capacity_chart(card, draft):
    cases = [c for c in ('4k-fit-P32', '4k-pressure-P32', 'overload-100k', 'recovery-16k') if c in MODEL.cells[card][draft]]
    labels = {'4k-fit-P32': '32 prompts that fit', '4k-pressure-P32': '32 prompts, pool too small',
              'overload-100k': '32 long prompts, overload', 'recovery-16k': '16 long prompts, 16K pool'}
    groups, body = [], []
    for case in cases:
        rows = []
        for a in THREE:
            c = MODEL.get(card, draft, case, a)
            n = c['expected']
            segs = [('full', c['full']), ('short', c['short'] + c['partial']), ('fail', c['refused'])]
            html = ''.join(f'<i class="seg {name}" style="width:{100 * v / n:.2f}%"></i>' for name, v in segs if v)
            text = f'<span class="c">{c["full"]}</span> of {n}'
            rows.append(f'<div class="row cap {ARM_CLASS[a]}"><span class="m">{ARM_SHORT[a]}</span>'
                        f'<span class="track stack">{html}</span><span class="v">{text}</span></div>')
            body.append(f'<tr><th scope="row">{labels[case]}</th><td>{ARM_NAMES[a]}</td><td>{c["full"]}</td>'
                        f'<td>{c["short"]}</td><td>{c["partial"]}</td><td>{c["refused"]}</td></tr>')
        groups.append(f'<div class="grp"><div class="gn">{labels[case]}<small>{escape(case)}</small></div><div class="rows">{"".join(rows)}</div></div>')
    figure = (f'<figure class="chart wide" id="{card}-{draft}-capacity"><figcaption><h4>How many long requests fit in memory</h4>'
              '<span>requests that reached full length · higher is better</span></figcaption>'
              f'{"".join(groups)}'
              '<p class="small capkey"><span class="swatch full"></span>Full length <span class="swatch short"></span>Stopped short or cut off '
              '<span class="swatch fail"></span>Refused or failed</p></figure>')
    table = ('<details class="tableview"><summary>Show this chart as a table</summary>'
             '<div class="scroll" tabindex="0" role="region" aria-label="Chart data"><table><thead><tr>'
             '<th scope="col">Scenario</th><th scope="col">Engine</th><th scope="col">Full length</th>'
             '<th scope="col">Stopped short</th><th scope="col">Cut off</th><th scope="col">Refused or failed</th></tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div></details>')
    return figure, table


# Table view of the whole matrix ----------------------------------------
def full_table(card, draft, arms):
    body = []
    build = BUILDS[card]
    for gid, title, stress, cases in GROUPS:
        for case in cases:
            for a in arms:
                c = MODEL.get(card, draft, case, a)
                if c is None:
                    body.append(f'<tr><th scope="row">{case}</th><td>{ARM_NAMES[a]}</td><td colspan="8">Not run</td></tr>')
                    continue
                s = c['speed'] or {}
                def num(k, fmt):
                    return f'<span class="n">{fmt(s[k])}</span>' if k in s else '—'
                p99 = f'<span class="n">{fms(s["ttft_p99"])}</span>' if 'ttft_p99' in s else '—'
                body.append(
                    f'<tr><th scope="row">{case}</th><td>{ARM_NAMES[a]}</td><td>{c["full"]}/{c["expected"]}</td>'
                    f'<td>{c["short"]}</td><td>{c["partial"]}</td><td>{c["refused"]}</td>'
                    f'<td>{num("tok_s", f1)}</td><td>{num("ttft_ms", fms)}</td><td>{p99}</td><td>{num("gap_p99_ms", fms)}</td>'
                    f'<td>{c["runs"]}</td></tr>')
    return ('<details class="tableview"><summary>Show every number as a table</summary>'
            '<div class="scroll" tabindex="0" role="region" aria-label="All scenario numbers">'
            '<table><thead><tr><th scope="col">Scenario</th><th scope="col">Engine</th><th scope="col">Full length</th>'
            '<th scope="col">Stopped short</th><th scope="col">Cut off</th><th scope="col">Refused or failed</th>'
            '<th scope="col">Output tok/s</th><th scope="col">First token p50 ms</th><th scope="col">First token p99 ms</th>'
            '<th scope="col">Gap p99 ms</th><th scope="col">Runs</th></tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>'
            '<p class="small">A dash means no verified measurement. Counts come from the request records. '
            'With fewer than 100 requests, p99 is the slowest request.</p></details>')


# Cards and take-aways ---------------------------------------------------
def ncases(card, draft):
    return len(MODEL.cells[card][draft])


def counts(card, draft, case):
    return {a: MODEL.get(card, draft, case, a) for a in THREE}


def headline_cards(card, draft):
    arms = MODEL.arms(card, draft)
    cases = ncases(card, draft)
    passed = len(MODEL.matched_all(card, draft))
    over = counts(card, draft, 'overload-100k')
    first = counts(card, draft, 'short-P1')
    build = BUILDS[card]
    meta = (f'{dict(CARDS)[card]} · LocalAI <a href="{build["localai"][1]}">{build["localai"][0]}</a> · '
            f'llama.cpp <a href="{build["llama"][1]}">{build["llama"][0]}</a> · {build["runs"]} · '
            f'<a href="{COMMON}data/paged/{build["files"][0]}">Raw data</a>')
    cards = [
        ('Scenarios run', f'{cases}', 'workloads', f'{len(arms)} engines or settings ran; {passed} scenarios passed every check on all three HTTP configurations and carry speed numbers.'),
        ('Overload, 32 long requests',
         f'{over["localai-on"]["full"]}<span class="of">/{over["localai-on"]["expected"]}</span>', 'reached full length with paging on',
         f'Unpaged LocalAI: {over["localai-off"]["full"]} of {over["localai-off"]["expected"]}. llama.cpp: {over["stock"]["full"]} of {over["stock"]["expected"]}.'),
    ]
    sp = [first[a]['speed'] for a in THREE]
    if all(sp) and all('ttft_ms' in s for s in sp):
        cards.append(('First token, one short request',
                      f'<span class="n">{fms(sp[1]["ttft_ms"])}</span>', 'ms with paging on',
                      f'llama.cpp: <span class="n">{fms(sp[0]["ttft_ms"])}</span> ms. Unpaged LocalAI: <span class="n">{fms(sp[2]["ttft_ms"])}</span> ms.'))
    else:
        cards.append(('First token, one short request', 'Not verified', '', 'The case did not pass every check.'))
    out = []
    for title, big, unit, line in cards:
        out.append(f'<div class="card"><h3>{title}</h3><p class="big">{big}<small>{unit}</small></p>'
                   f'<p class="delta">{line}</p><p class="meta">{meta}</p></div>')
    return '<div class="cards">' + ''.join(out) + '</div>'


def takeaways(card, draft):
    sentences = []
    arms = MODEL.arms(card, draft)
    over = counts(card, draft, 'overload-100k')
    press = counts(card, draft, '4k-pressure-P32')
    rec = counts(card, draft, 'recovery-16k')
    sentences.append(
        f'Under overload, with 32 simultaneous long requests, LocalAI with paging reached full length on '
        f'{over["localai-on"]["full"]} of {over["localai-on"]["expected"]}, unpaged LocalAI on {over["localai-off"]["full"]} and llama.cpp on {over["stock"]["full"]}.')
    sentences.append(
        f'The same holds when 32 prompts of 4,096 tokens meet a 100,000-token pool: {press["localai-on"]["full"]} of 32 reached full length with paging, '
        f'{press["localai-off"]["full"]} unpaged, and {press["stock"]["full"]} on llama.cpp, which refused {press["stock"]["refused"]} and cut off {press["stock"]["partial"]}.')
    sentences.append(
        f'After a memory squeeze (16 long prompts in a 16,384-token pool), paged LocalAI finished {rec["localai-on"]["full"]} of {rec["localai-on"]["expected"]}, '
        f'unpaged LocalAI {rec["localai-off"]["full"]} and llama.cpp {rec["stock"]["full"]}.')
    first = counts(card, draft, 'short-P1')
    sp = [first[a]['speed'] for a in THREE]
    if all(sp) and all('ttft_ms' in s for s in sp):
        sentences.append(
            f'For a single short request, the first token took {fms(sp[1]["ttft_ms"])} ms on paged LocalAI, {fms(sp[2]["ttft_ms"])} ms unpaged and '
            f'{fms(sp[0]["ttft_ms"])} ms on llama.cpp' + (' (median of 3 runs).' if first['stock']['runs'] == 3 else ' (1 run).'))
    passed = len(MODEL.matched_all(card, draft))
    extra = ''
    if 'ollama' in arms:
        done = MODEL.cells[card][draft].values()
        extra = (f' Ollama ran {sum("ollama" in v for v in done)} scenarios and Strata {sum("strata" in v for v in done)}; '
                 'only their counts are shown, because their interface and weights differ.')
    sentences.append(
        f'Only {passed} of {ncases(card, draft)} scenarios passed every check on all three configurations, so speed is compared in those only. '
        f'On the other scenarios, read the counts, not a speed ranking.{extra}')
    return sentences


# Panels -----------------------------------------------------------------
LEGEND = ('<div class="legend" aria-label="Legend"><span class="k"><b class="mk">●</b> All reached full length</span>'
          '<span class="k"><b class="mk">◐</b> Some reached full length</span>'
          '<span class="k"><b class="mk">○</b> None reached full length</span>'
          '<span class="k"><span class="nr">Not run</span> No data for this engine</span></div>')


def view(card, draft, arms, title, first_view):
    figs = []
    throughput = ('short-P1', 'short-P4', 'short-P8', 'short-P16', 'short-P32')
    labels = {c: f'{c.split("P")[1]} at once' for c in throughput}
    labels['short-P1'] = '1 request'
    f1_, t1 = speed_chart(card, draft, 'throughput', 'Output speed by concurrent requests', 'output tokens/s, all streams together', throughput, 'tok_s', True, labels)
    longs = ('long-4096', 'long-16384', 'long-32768', 'long-65536')
    ll = {c: f'{int(c.split("-")[1]):,}-token prompt' for c in longs}
    f2_, t2 = speed_chart(card, draft, 'ttft', 'First-token time by prompt length', 'milliseconds, median (range over runs)', longs, 'ttft_ms', False, ll)
    f3_, t3 = capacity_chart(card, draft)
    charts = ''.join(f'<div class="chartbox">{f}{t}</div>' for f, t in ((f1_, t1), (f2_, t2), (f3_, t3)) if f)
    pending = [name for name in ('Strata', 'Ollama') if name.lower() not in [ARM_NAMES[a].lower() for a in arms]]
    absent = ''
    if pending:
        absent = f'<p class="small">{" and ".join(pending)}: not run on this card, so the matrix has no column for them.</p>'
    take = ''.join(f'<li>{s}</li>' for s in takeaways(card, draft))
    return (f'<div class="view" data-view="{draft}"{"" if first_view else " hidden"}>'
            f'<h3 class="sub">What to take away{title}</h3><ul class="takeaway-box">{take}</ul>'
            f'{headline_cards(card, draft)}'
            f'<h3 class="sub" id="matrix-{card}-{draft}">Scenario matrix{title}</h3>'
            '<p class="intro2">Rows are scenarios. Columns are engines. Each cell shows how many requests reached full length, '
            'then speed where the case passed every check. First-token time shows p50/p99 when there is more than one request.</p>'
            f'{LEGEND}{matrix(card, draft, arms)}{absent}{full_table(card, draft, arms)}'
            f'<h3 class="sub">Charts{title}</h3><div class="charts">{charts}</div></div>')


def panel(card, name, selected):
    if card not in BUILDS:
        return (f'<section class="panel" id="panel-{card}" data-gpu="{card}" aria-labelledby="h-{card}"{"" if card == selected else " hidden"}>'
                f'<div class="panelhead"><h2 id="h-{card}">{name}</h2><p class="status">Not run</p></div>'
                f'<p class="lead">Paged serving has not been run on {name}. The scenario matrix, charts and numbers appear here when it is.</p>'
                '</section>')
    build = BUILDS[card]
    drafts = [d for d in ('none', 'MTP') if d in MODEL.cells[card]]
    lead = {
        'gb10': 'On GB10, paged serving ran in two blocks: drafting off, and built-in multi-token prediction. One run per scenario.',
        'rtx5090': 'On RTX 5090, drafting was off. One run per scenario, plus two more runs for 7 scenarios.',
    }[card]
    pins = (f'LocalAI <a href="{build["localai"][1]}">{build["localai"][0]}</a> · llama.cpp '
            f'<a href="{build["llama"][1]}">{build["llama"][0]}</a> · {build["runs"]} · '
            f'<a href="{COMMON}data/paged/{build["files"][0]}">Case results</a> · '
            f'<a href="{COMMON}data/paged/{build["files"][1]}">Request records</a>')
    selector = ''
    if len(drafts) > 1:
        selector = ('<div class="viewsel" role="group" aria-label="Drafting"><span class="selabel">Drafting</span><div class="devices">'
                    '<button type="button" data-view="none" aria-pressed="true">Off</button>'
                    '<button type="button" data-view="MTP" aria-pressed="false">Multi-token prediction</button></div></div>')
    views = ''.join(view(card, d, MODEL.arms(card, d), '' if len(drafts) == 1 else (' · drafting off' if d == 'none' else ' · multi-token prediction'), i == 0)
                    for i, d in enumerate(drafts))
    return (f'<section class="panel" id="panel-{card}" data-gpu="{card}" aria-labelledby="h-{card}"{"" if card == selected else " hidden"}>'
            f'<div class="panelhead"><h2 id="h-{card}">{name}</h2><p class="status">Measured on older builds</p></div>'
            f'<p class="lead">{lead}</p><p class="provenance">{pins}</p>{selector}{views}</section>')


def earlier():
    """The first-sweep values that the three-run medians replaced."""
    rows = []
    for case, arms in sorted(MODEL.cells['rtx5090']['none'].items()):
        for a in THREE:
            c = arms[a]
            if c['runs'] == 3:
                f = c['first']
                rows.append(f'<tr><th scope="row">{case}</th><td>{ARM_NAMES[a]}</td>'
                            f'<td><span class="n">{f1(f["tok_s"])}</span></td><td><span class="n">{fms(f["ttft_ms"])}</span></td>'
                            f'<td><span class="n">{f1(c["speed"]["tok_s"])}</span></td><td><span class="n">{fms(c["speed"]["ttft_ms"])}</span></td></tr>')
    return ('<section id="earlier" class="prose"><h2>Earlier runs</h2>'
            '<details class="tableview"><summary>First-sweep values that three-run medians replaced (RTX 5090)</summary>'
            '<p class="small">The main view shows the median of three runs for these cases. These are the single first runs, kept for the record.</p>'
            '<div class="scroll" tabindex="0" role="region" aria-label="Earlier runs"><table><thead><tr><th scope="col">Scenario</th>'
            '<th scope="col">Engine</th><th scope="col">First run tok/s</th><th scope="col">First run first token ms</th>'
            '<th scope="col">3-run median tok/s</th><th scope="col">3-run median first token ms</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></details>'
            f'<p class="small">Older write-ups: <a href="paged.html">Paged serving under 35 workloads</a> · '
            '<a href="extended.html">Prompt lengths and concurrent requests</a>.</p></section>')


def sections(selected='gb10'):
    buttons = ''.join(f'<button type="button" value="{c}" aria-pressed="{str(c == selected).lower()}">{n}'
                      f'{"" if c in BUILDS else "<span class=\"dot\" title=\"Not run\"></span>"}</button>' for c, n in CARDS)
    panels = ''.join(panel(c, n, selected) for c, n in CARDS)
    return buttons, panels


def read_guide():
    return (
        '<section id="read" class="prose"><h2>How to read this</h2><ul>'
        '<li><strong>Full length</strong> means the stream ended normally and produced at least 90 percent of the requested tokens. '
        'Stopped short, cut off, and refused or failed requests are counted apart.</li>'
        '<li><strong>Speed appears only when a scenario passed every check on all three configurations</strong> (llama.cpp, LocalAI paged, LocalAI unpaged): '
        'exact input lengths, exact output caps, no repeated text. Otherwise the cell shows counts only. Counts say how much work finished, not how well it was answered.</li>'
        '<li><strong>Paged and unpaged LocalAI change two settings together</strong>: paging with preemption and an adaptive prefill budget, against paging off and a prefill budget of zero. The results cannot separate the two effects.</li>'
        '<li><strong>Weights, settings and builds.</strong> llama.cpp and both LocalAI settings run the same APEX I-Balanced v2 weights over streamed HTTP completions, with a unified KV cache and a logical batch of 2,048. '
        'Ollama and Strata ran separate tests through their own interfaces, and Strata ran its balanced model. They cover only a few scenarios, with counts only. '
        'On RTX 5090, cases with 16 or 32 slots use a physical microbatch of 256 on all three; on GB10 the logs do not show the effective microbatch in every run. '
        'The builds below are older than the current LocalAI build on the front page: paged serving has not been re-run on it.</li>'
        '<li><strong>Not shown.</strong> Prompts of 200K and 400K tokens are under re-measurement and have no cell here. Cards with no paged-serving run show Not run.</li>'
        '</ul></section>')


def render():
    buttons, panels = sections()
    return {'buttons': buttons, 'panels': panels, 'read': read_guide(), 'earlier': earlier()}


def teaser():
    """Landing page section: three facts and a link."""
    over = counts('gb10', 'none', 'overload-100k')
    rec = counts('gb10', 'none', 'recovery-16k')
    return (
        '<section id="paged" class="prose teaser"><h2>Paged serving under 35 workloads</h2>'
        '<p class="intro2">Short bursts, shared prefixes, mixed traffic, overload and long context, on GB10 and RTX 5090. '
        'A scenario matrix shows who handled each workload and how it went.</p>'
        '<div class="facts">'
        f'<div><b>{over["localai-on"]["full"]}/{over["localai-on"]["expected"]}</b><span>long requests reached full length under overload with paging. Unpaged: {over["localai-off"]["full"]}. llama.cpp: {over["stock"]["full"]}.</span></div>'
        f'<div><b>{rec["localai-on"]["full"]}/{rec["localai-on"]["expected"]}</b><span>finished after the memory squeeze in a 16,384-token pool. Unpaged: {rec["localai-off"]["full"]}. llama.cpp: {rec["stock"]["full"]}.</span></div>'
        f'<div><b>{len(MODEL.matched_all("gb10", "none"))} of 35</b><span>scenarios passed every check on GB10, so only those carry speed numbers.</span></div>'
        '</div><p><a class="go" href="paged-serving.html">Open the scenario matrix <span>→</span></a></p></section>')
