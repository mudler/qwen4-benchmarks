"""Charts of the paged serving page, drawn as static inline SVG and HTML.

No script and no external request. Colours come from the engine classes in style.css.
Every mark also differs in shape or pattern, so colour alone never carries meaning.
Rules, checked in test_paged.py:
- Speed charts use only cases that passed every check on all three HTTP configurations.
- A scenario that was not run or not verified has no mark, never a zero.
- Every figure has a table view with the same numbers.
"""
from html import escape
from math import log10

import paged

SHAPES = {'stock': 'sq', 'localai-on': 'ci', 'localai-off': 'co', 'ollama': 'di', 'strata': 'tr', 'basalt': 'hx'}
SHORT = {'stock': 'llama.cpp', 'localai-on': 'Paged', 'localai-off': 'Unpaged', 'ollama': 'Ollama', 'strata': 'Strata', 'basalt': 'Basalt'}
THREE = paged.THREE


def cases_of(card, draft):
    return [c for _, _, _, cases in paged.GROUPS for c in cases if c in paged.MODEL.cells[card][draft]]


def speed(card, draft, case, arm, key):
    cell = paged.MODEL.get(card, draft, case, arm)
    if cell and cell['speed'] and key in cell['speed']:
        return cell['speed'][key]
    return None


def num(value, key):
    """A measured number, marked so the tests can find it in the data."""
    shown = paged.fms(value) if key in ('ttft_ms', 'ttft_p99', 'gap_p99_ms') else paged.f1(value)
    return f'<span class="n">{shown}</span>'


def plain(value):
    return f'{value:,.0f}' if value >= 100 else f'{value:,.1f}'


def names(arms):
    return [paged.ARM_NAMES[a] for a in arms]


def legend(arms):
    items = ''.join(f'<span class="lk {paged.ARM_CLASS[a]}"><i class="mkr {SHAPES[a]}" aria-hidden="true"></i>{paged.ARM_NAMES[a]}</span>'
                    for a in arms)
    return f'<p class="lg" aria-label="Engines">{items}</p>'


def table(head, body, label='Chart data', summary='Show this chart as a table', note=''):
    cols = ''.join(f'<th scope="col">{h}</th>' for h in head)
    return (f'<details class="tableview"><summary>{summary}</summary>'
            f'<div class="scroll" tabindex="0" role="region" aria-label="{label}">'
            f'<table><thead><tr>{cols}</tr></thead><tbody>{"".join(body)}</tbody></table></div>{note}</details>')


def box(card, draft, key, title, unit, inner, tbl, wide=False, lead=''):
    cls = 'chart wide' if wide else 'chart'
    return (f'<div class="chartbox{" wide" if wide else ""}"><figure class="{cls}" id="{card}-{draft}-{key}">'
            f'<figcaption><h4>{title}</h4><span>{unit}</span></figcaption>{lead}{inner}</figure>{tbl}</div>')


# Scoreboard --------------------------------------------------------------
def kind_of(cell):
    if cell is None:
        return 'nr'
    return paged.status(cell)[0]


def tally(card, draft, arm):
    count = {'all': 0, 'some': 0, 'zero': 0, 'nr': 0}
    for case in cases_of(card, draft):
        count[kind_of(paged.MODEL.get(card, draft, case, arm))] += 1
    return count


def plural(n, one, many):
    return f'{n} {one if n == 1 else many}'


def scoreboard(card, draft, arms):
    total = len(cases_of(card, draft))
    tallies = {a: tally(card, draft, a) for a in arms}
    best = tallies['localai-on']['all']
    others = {a: tallies[a]['all'] for a in ('localai-off', 'stock') if a in tallies}
    if best == total and others and len(set(others.values())) == 1:
        title = (f'Paged LocalAI finished every request in all {total} scenarios. '
                 f'Unpaged LocalAI and llama.cpp did in {next(iter(others.values()))}.')
    else:
        parts = ', '.join(f'{paged.ARM_NAMES[a]} in {n}' for a, n in others.items())
        title = f'Paged LocalAI finished every request in {best} of {total} scenarios; {parts}.'
    rows, body = [], []
    spec = (('all', '●', 'All requests full length'), ('some', '◐', 'Some full length'),
            ('zero', '○', 'None full length'), ('nr', '', 'Not run'))
    for a in arms:
        t = tallies[a]
        segs = ''.join(
            f'<i class="sg g-{k}" style="flex:{t[k]} 0 0" title="{escape(paged.ARM_NAMES[a])}: {t[k]} of {total} scenarios, {words.lower()}">'
            f'<b>{mark} {t[k]}</b></i>' for k, mark, words in spec if t[k])
        rows.append(f'<div class="sbrow {paged.ARM_CLASS[a]}"><span class="sbn"><i class="mkr {SHAPES[a]}" aria-hidden="true"></i>{paged.ARM_NAMES[a]}</span>'
                    f'<span class="sbt" role="img" aria-label="{escape(paged.ARM_NAMES[a])}: {t["all"]} all full length, {t["some"]} some, {t["zero"]} none, {t["nr"]} not run">{segs}</span></div>')
        body.append(f'<tr><th scope="row">{paged.ARM_NAMES[a]}</th><td>{t["all"]}</td><td>{t["some"]}</td><td>{t["zero"]}</td><td>{t["nr"]}</td></tr>')
    key = ('<p class="small capkey"><span class="sw g-all"></span>● All requests full length '
           '<span class="sw g-some"></span>◐ Some full length <span class="sw g-zero"></span>○ None full length '
           '<span class="sw g-nr"></span>Not run</p>')
    inner = f'<div class="sb">{"".join(rows)}</div>{key}'
    tbl = table(['Engine', 'All full length', 'Some', 'None', 'Not run'], body, 'Scoreboard data')
    return box(card, draft, 'scoreboard', title, f'scenarios out of {total}, by how many requests reached full length', inner, tbl, wide=True)


# Map ---------------------------------------------------------------------
def heat_cell(cell):
    if cell is None:
        return '<td class="hc nr"><span>Not run</span></td>'
    kind, mark, words = paged.status(cell)
    return (f'<td class="hc s-{kind}" title="{escape(words)}"><b aria-hidden="true">{mark}</b>'
            f'<span>{cell["full"]}/{cell["expected"]}</span><span class="sr"> {words}</span></td>')


def heatmap(card, draft, arms):
    head = ''.join(f'<th scope="col" class="{paged.ARM_CLASS[a]} eh"><i class="mkr {SHAPES[a]}" aria-hidden="true"></i>{SHORT[a]}</th>' for a in arms)
    body = []
    for _, title, _, cases in paged.GROUPS:
        body.append(f'<tr class="hgrow"><th scope="colgroup" colspan="{len(arms) + 1}">{title}</th></tr>')
        for case in cases:
            cells = ''.join(heat_cell(paged.MODEL.get(card, draft, case, a)) for a in arms)
            body.append(f'<tr><th scope="row"><a href="#m-{card}-{draft}-{case}">{paged.describe(case)}</a><code>{case}</code></th>{cells}</tr>')
    return ('<div class="chartbox wide"><figure class="hm" id="{0}-{1}-map"><figcaption><h4>Which scenarios split the engines</h4>'
            '<span>one row per scenario, requests at full length out of requests sent · select a row to open its matrix entry</span></figcaption>'
            '<div class="scroll heat" tabindex="0" role="region" aria-label="Scenario map, scrolls sideways">'
            '<table><thead><tr><th scope="col">Scenario</th>{2}</tr></thead><tbody>{3}</tbody></table></div></figure></div>'
            ).format(card, draft, head, ''.join(body))


# Capacity ----------------------------------------------------------------
def capacity(card, draft):
    cases = [c for c in ('4k-fit-P16', '4k-fit-P32', 'recovery-16k', '4k-pressure-P32', 'overload-100k') if c in paged.MODEL.cells[card][draft]]
    labels = {'4k-fit-P16': '16 prompts that fit', '4k-fit-P32': '32 prompts that fit',
              'recovery-16k': '16 long prompts, 16K pool', '4k-pressure-P32': '32 prompts, pool too small',
              'overload-100k': '32 long prompts, overload'}
    groups, body = [], []
    for case in cases:
        rows = []
        for a in THREE:
            c = paged.MODEL.get(card, draft, case, a)
            n = c['expected']
            segs = [('full', c['full']), ('short', c['short'] + c['partial']), ('fail', c['refused'])]
            html = ''.join(f'<i class="seg {name}" style="width:{100 * v / n:.2f}%"></i>' for name, v in segs if v)
            rows.append(f'<div class="row cap {paged.ARM_CLASS[a]}"><span class="m">{paged.ARM_SHORT[a]}</span>'
                        f'<span class="track stack">{html}</span><span class="v"><span class="c">{c["full"]}</span> of {n}</span></div>')
            body.append(f'<tr><th scope="row">{labels[case]}</th><td>{paged.ARM_NAMES[a]}</td><td>{c["full"]}</td>'
                        f'<td>{c["short"]}</td><td>{c["partial"]}</td><td>{c["refused"]}</td></tr>')
        groups.append(f'<div class="grp"><div class="gn">{labels[case]}<small>{escape(case)}</small></div><div class="rows">{"".join(rows)}</div></div>')
    over = paged.MODEL.get(card, draft, 'overload-100k', 'localai-on')
    stock = paged.MODEL.get(card, draft, 'overload-100k', 'stock')
    off = paged.MODEL.get(card, draft, 'overload-100k', 'localai-off')
    title = (f'When 32 long requests overflow memory, paged LocalAI finished {over["full"]} of {over["expected"]}; '
             f'unpaged LocalAI finished {off["full"]} and llama.cpp {stock["full"]}')
    key = ('<p class="small capkey"><span class="swatch full"></span>Full length <span class="swatch short"></span>Stopped short or cut off '
           '<span class="swatch fail"></span>Refused or failed</p>')
    tbl = table(['Scenario', 'Engine', 'Full length', 'Stopped short', 'Cut off', 'Refused or failed'], body)
    return box(card, draft, 'capacity', title, 'requests that reached full length · higher is better',
               f'{"".join(groups)}{key}', tbl, wide=True)


# SVG line panels ---------------------------------------------------------
W, H = 440, 270
L, R, T, B = 58, 104, 34, 58


def marker(arm, x, y):
    shape = SHAPES[arm]
    if shape == 'sq':
        return f'<rect class="pt" x="{x - 5:.1f}" y="{y - 5:.1f}" width="10" height="10"/>'
    if shape == 'ci':
        return f'<circle class="pt" cx="{x:.1f}" cy="{y:.1f}" r="5.5"/>'
    if shape == 'co':
        return f'<circle class="pt hol" cx="{x:.1f}" cy="{y:.1f}" r="8"/>'
    if shape == 'di':
        return f'<polygon class="pt" points="{x:.1f},{y - 7:.1f} {x + 7:.1f},{y:.1f} {x:.1f},{y + 7:.1f} {x - 7:.1f},{y:.1f}"/>'
    if shape == 'hx':
        return f'<polygon class="pt" points="{x - 7:.1f},{y:.1f} {x - 3.5:.1f},{y - 6:.1f} {x + 3.5:.1f},{y - 6:.1f} {x + 7:.1f},{y:.1f} {x + 3.5:.1f},{y + 6:.1f} {x - 3.5:.1f},{y + 6:.1f}"/>'
    return f'<polygon class="pt" points="{x:.1f},{y - 6.5:.1f} {x + 6.5:.1f},{y + 5:.1f} {x - 6.5:.1f},{y + 5:.1f}"/>'


def ticks(low, top, log):
    """Axis ticks that cover top, and for a log axis also low."""
    if log:
        base = [m * 10 ** k for k in range(1, 7) for m in (1, 2, 5)]
        lo = max([t for t in base if t <= low * .9] or [base[0]])
        hi = min([t for t in base if t >= top * 1.1] or [base[-1]])
        return [t for t in base if lo <= t <= hi]
    step = next(s * 10 ** k for k in range(-1, 6) for s in (1, 2, 2.5, 5) if top / (s * 10 ** k) <= 4.5)
    out, v = [], 0
    while True:
        out.append(v)
        if v >= top * 1.05:
            return out
        v += step


def line_panel(title, cats, series, unit, log=False):
    """series: list of (arm, [value or None for every category])."""
    values = [v for _, vs in series for v in vs if v is not None]
    if not values:
        return ''
    top = max(values)
    ts = ticks(min(values), top, log)
    ymax = ts[-1]
    if log:
        ymin = ts[0]
        lo, hi = log10(ymin), log10(ymax)
        ypos = lambda v: T + (H - T - B) * (1 - (log10(max(v, ymin)) - lo) / (hi - lo))
    else:
        ypos = lambda v: T + (H - T - B) * (1 - v / ymax)
    n = len(cats)
    xs = [L + (W - L - R) * (i + .5) / n for i in range(n)]
    out = [f'<svg class="lp" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>']
    out.append(f'<text class="pt-title" x="{L - 46}" y="14">{escape(title)}</text>')
    for t in ts:
        y = ypos(t)
        out.append(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{y:.1f}" y2="{y:.1f}"/>'
                   f'<text class="tick" x="{L - 8}" y="{y + 4:.1f}" text-anchor="end">{t:,.0f}</text>')
    out.append(f'<line class="axis" x1="{L}" x2="{W - R}" y1="{H - B}" y2="{H - B}"/>')
    out.append(f'<text class="unit" x="{L - 46}" y="{(T + H - B) / 2:.1f}" transform="rotate(-90 {L - 46} {(T + H - B) / 2:.1f})" text-anchor="middle">{escape(unit)}</text>')
    for i, c in enumerate(cats):
        missing = all(vs[i] is None for _, vs in series)
        out.append(f'<text class="tick" x="{xs[i]:.1f}" y="{H - B + 17}" text-anchor="middle">{escape(c)}</text>')
        if missing:
            out.append(f'<text class="nv" x="{xs[i]:.1f}" y="{H - B + 31}" text-anchor="middle">not verified</text>')
    labels = []
    for arm, vs in sorted(series, key=lambda sv: sv[0] != 'localai-off'):
        pts = [(xs[i], ypos(v), v) for i, v in enumerate(vs) if v is not None]
        if not pts:
            continue
        cls = f'{paged.ARM_CLASS[arm]}'
        g = [f'<g class="ser {cls}">']
        run = []
        for i, v in enumerate(vs):
            if v is None:
                if len(run) > 1:
                    g.append('<polyline class="ln" points="' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in run) + '"/>')
                run = []
            else:
                run.append((xs[i], ypos(v)))
        if len(run) > 1:
            g.append('<polyline class="ln" points="' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in run) + '"/>')
        g.extend(marker(arm, x, y) for x, y, _ in pts)
        g.append('</g>')
        out.append(''.join(g))
        x, y, v = pts[-1]
        labels.append([y, arm, x, v])
    labels.sort()
    for i in range(1, len(labels)):
        labels[i][0] = max(labels[i][0], labels[i - 1][0] + 13)
    for y, arm, x, v in labels:
        out.append(f'<text class="end" x="{x + 11:.1f}" y="{y + 4:.1f}"><tspan class="{paged.ARM_CLASS[arm]} nm">{SHORT[arm]}</tspan> {plain(v)}</text>')
    out.append('</svg>')
    return ''.join(out)


def panels(items):
    return ('<div class="svgbox" tabindex="0" role="region" aria-label="Chart, scrolls sideways on narrow screens">'
            '<div class="pgrid">' + ''.join(items) + '</div></div>')


def series_for(card, draft, cases, key, arms=THREE):
    return [(a, [speed(card, draft, c, a, key) for c in cases]) for a in arms]


def values_table(card, draft, cases, labels, key, unit, arms=THREE):
    body = []
    for c in cases:
        for a in arms:
            v = speed(card, draft, c, a, key)
            body.append(f'<tr><th scope="row">{labels[c]}</th><td>{paged.ARM_NAMES[a]}</td>'
                        f'<td>{num(v, key) if v is not None else "Not verified"}</td></tr>')
    return table(['Scenario', 'Engine', unit], body)


def shown_arms(card, draft, cases, key, arms=THREE):
    return [a for a in arms if any(speed(card, draft, c, a, key) is not None for c in cases)]


SHORTS = ('short-P1', 'short-P4', 'short-P8', 'short-P16', 'short-P32')
SHORT_LABEL = {c: c.split('P')[1] for c in SHORTS}
LONGS = ('long-4096', 'long-16384', 'long-32768', 'long-65536')
LONG_LABEL = {c: f'{int(c.split("-")[1]):,}' for c in LONGS}


def count_verified(card, draft, cases, key, arm='localai-on'):
    return [c for c in cases if speed(card, draft, c, arm, key) is not None]


def throughput(card, draft):
    got = count_verified(card, draft, SHORTS, 'tok_s')
    arms = shown_arms(card, draft, SHORTS, 'tok_s')
    if len(got) < 2:
        return ''
    cats = [SHORT_LABEL[c] for c in SHORTS]
    first, last = got[0], got[-1]
    if len(got) > 1:
        title = (f'Total output speed rises with more simultaneous requests: paged LocalAI made '
                 f'{plain(speed(card, draft, first, "localai-on", "tok_s"))} tok/s with {SHORT_LABEL[first]} and '
                 f'{plain(speed(card, draft, last, "localai-on", "tok_s"))} tok/s with {SHORT_LABEL[last]}')
    else:
        title = 'Output speed with simultaneous requests: only one burst size passed every check'
    svg = line_panel('Output speed, all streams together', cats, series_for(card, draft, SHORTS, 'tok_s', arms), 'output tokens per second')
    tbl = values_table(card, draft, SHORTS, SHORT_LABEL, 'tok_s', 'Output tok/s')
    return box(card, draft, 'throughput', title, 'by requests at once, each 128 tokens in and out · higher is better',
               legend(arms) + panels([svg]), tbl, lead='<p class="small">Burst sizes with no mark did not pass every check on all three engines.</p>')


def scenario_dots(card, draft, key, title, unit, key_name, cases, labels, note, arms=THREE, better='higher is better', axis_label=''):
    rows = [c for c in cases if any(speed(card, draft, c, a, key) is not None for a in arms)]
    if not rows:
        return ''
    values = [speed(card, draft, c, a, key) for c in rows for a in arms if speed(card, draft, c, a, key) is not None]
    stops = ticks(0, max(values), False)
    top = stops[-1]
    body, trs = [], []
    for c in rows:
        dots = []
        have = [(a, speed(card, draft, c, a, key)) for a in arms if speed(card, draft, c, a, key) is not None]
        for a, v in have:
            lane = arms.index(a)
            dots.append(f'<i class="mkr dt {SHAPES[a]} {paged.ARM_CLASS[a]}" style="left:{100 * v / top:.2f}%;top:{.15 + .95 * lane:.2f}rem" '
                        f'title="{escape(paged.ARM_NAMES[a])}: {plain(v)}"></i>')
            trs.append(f'<tr><th scope="row">{labels.get(c, c)}</th><td>{paged.ARM_NAMES[a]}</td><td>{num(v, key)}</td></tr>')
        lo, hi = min(v for _, v in have), max(v for _, v in have)
        rng = f'{plain(lo)} to {plain(hi)}' if hi != lo else plain(lo)
        body.append(f'<div class="dprow"><div class="dpl">{labels.get(c, c)}<small>{escape(c)}</small></div>'
                    f'<div class="dpt" style="height:{.3 + .95 * len(arms):.2f}rem">{"".join(dots)}</div><div class="dpv">{rng}</div></div>')
    axis = ''.join(f'<span style="left:{100 * t / top:.2f}%">{t:,.0f}</span>' for t in stops)
    body.append(f'<div class="dprow dpax"><div class="dpl">{escape(axis_label)}</div><div class="dpa">{axis}</div><div></div></div>')
    inner = f'{legend(arms)}<div class="svgbox"><div class="dp">{"".join(body)}</div></div><p class="small">{note}</p>'
    tbl = table(['Scenario', 'Engine', unit], trs)
    return box(card, draft, key_name, title, f'{unit} · {better}', inner, tbl, wide=True)


def verified_labels(card, draft):
    return {c: paged.describe(c)[0].upper() + paged.describe(c)[1:] for c in cases_of(card, draft)}


def speed_dots(card, draft):
    cases = cases_of(card, draft)
    rows = [c for c in cases if all(speed(card, draft, c, a, 'tok_s') is not None for a in THREE)]
    if not rows:
        return ''
    ahead = sum(speed(card, draft, c, 'localai-on', 'tok_s') >= speed(card, draft, c, 'stock', 'tok_s') for c in rows)
    title = (f'In the {len(rows)} scenarios that passed every check, paged LocalAI produced at least as many tokens per second '
             f'as llama.cpp in {ahead}' + (' (all of them)' if ahead == len(rows) else ''))
    return scenario_dots(card, draft, 'tok_s', title, 'output tokens/s, all streams together', 'speed', cases,
                         verified_labels(card, draft), 'Only scenarios that passed every check on all three engines appear. Open the table for the numbers.', axis_label='output tokens per second')


def ttft_concurrency(card, draft):
    got = count_verified(card, draft, SHORTS, 'ttft_ms')
    if len(got) < 2:
        return ''
    arms = shown_arms(card, draft, SHORTS, 'ttft_ms')
    cats = [SHORT_LABEL[c] for c in SHORTS]
    p99 = {a: [speed(card, draft, c, a, 'ttft_p99') if speed(card, draft, c, a, 'ttft_p99') is not None else speed(card, draft, c, a, 'ttft_ms')
               for c in SHORTS] for a in arms}
    s50 = series_for(card, draft, SHORTS, 'ttft_ms', arms)
    s99 = [(a, p99[a]) for a in arms]
    last = got[-1]
    def slow(arm):
        v = speed(card, draft, last, arm, 'ttft_p99')
        return v if v is not None else speed(card, draft, last, arm, 'ttft_ms')
    title = (f'With {SHORT_LABEL[last]} requests at once, the slowest first token took {plain(slow("localai-on"))} ms on paged LocalAI '
             f'and {plain(slow("stock"))} ms on llama.cpp')
    p = [line_panel('Median (p50)', cats, s50, 'milliseconds'), line_panel('Slowest 1 percent (p99)', cats, s99, 'milliseconds')]
    body = []
    for c in SHORTS:
        for a in arms:
            v50, v99 = speed(card, draft, c, a, 'ttft_ms'), speed(card, draft, c, a, 'ttft_p99')
            if v50 is None:
                body.append(f'<tr><th scope="row">{SHORT_LABEL[c]}</th><td>{paged.ARM_NAMES[a]}</td><td>Not verified</td><td>Not verified</td></tr>')
            else:
                body.append(f'<tr><th scope="row">{SHORT_LABEL[c]}</th><td>{paged.ARM_NAMES[a]}</td><td>{num(v50, "ttft_ms")}</td>'
                            f'<td>{num(v99, "ttft_p99") if v99 is not None else "same, one request"}</td></tr>')
    tbl = table(['Requests at once', 'Engine', 'p50 ms', 'p99 ms'], body)
    return box(card, draft, 'ttft-load', title, 'milliseconds to the first token · lower is better',
               legend(arms) + panels(p), tbl, wide=True,
               lead='<p class="small">With one request, p50 and p99 are the same. With fewer than 100 requests, p99 is the slowest request.</p>')


def ttft_length(card, draft):
    got = count_verified(card, draft, LONGS, 'ttft_ms')
    if len(got) < 2:
        return ''
    arms = shown_arms(card, draft, LONGS, 'ttft_ms')
    cats = [LONG_LABEL[c] for c in LONGS]
    last = got[-1]
    a, b = speed(card, draft, last, 'localai-on', 'ttft_ms'), speed(card, draft, last, 'stock', 'ttft_ms')
    if len(got) > 1:
        title = (f'A {LONG_LABEL[last]}-token prompt took {a / 1000:.1f} s to the first token on paged LocalAI '
                 f'and {b / 1000:.1f} s on llama.cpp; the wait grows with prompt length')
    else:
        title = 'First-token time by prompt length: only one prompt length passed every check'
    svg = line_panel('One request, one slot', cats, series_for(card, draft, LONGS, 'ttft_ms', arms), 'milliseconds, log scale', log=True)
    tbl = values_table(card, draft, LONGS, LONG_LABEL, 'ttft_ms', 'First token ms')
    return box(card, draft, 'ttft-length', title, 'milliseconds by prompt length in tokens · lower is better',
               legend(arms) + panels([svg]), tbl, lead='<p class="small">Prompt lengths with no mark did not pass every check on all three engines.</p>')


def gaps(card, draft):
    cases = cases_of(card, draft)
    rows = [c for c in cases if any(speed(card, draft, c, a, 'gap_p99_ms') is not None for a in THREE)]
    if not rows:
        return ''
    values = [speed(card, draft, c, a, 'gap_p99_ms') for c in rows for a in THREE if speed(card, draft, c, a, 'gap_p99_ms') is not None]
    title = (f'In {len(rows)} verified scenarios, 99 of 100 pauses between streamed tokens were shorter than '
             f'{plain(max(values))} ms')
    return scenario_dots(card, draft, 'gap_p99_ms', title, 'milliseconds between tokens, 99th percentile', 'gap', cases,
                         verified_labels(card, draft),
                         'A pause is the time between two chunks of one stream. Shown only where the burst sent over 1,000 chunks and passed every check.',
                         better='lower is better', axis_label='milliseconds')


def charts(card, draft, arms):
    """The charts after the matrix, in reading order. A chart with fewer than two verified points is left out."""
    return [capacity(card, draft), throughput(card, draft), ttft_length(card, draft), speed_dots(card, draft),
            ttft_concurrency(card, draft), gaps(card, draft)]
