#!/usr/bin/env python3
"""SVG charts from the aggregate CSV files (standard library only).

  python3 charts.py --data DATA_DIR --out CHART_DIR

Reads summary_cells.csv, summary_reps.csv and suspects.csv from DATA_DIR. Writes, for every context that has data:
  throughput-<ctx>.svg  end-to-end output tokens per second (wall time includes the prefill wait) against streams
  decode-<ctx>.svg      per-stream decode speed (1000 / median time per output token) against streams
  ttft-<ctx>.svg        median time to first token against streams
  prefill-<ctx>.svg     server-reported prefill speed of single-request cells against prompt length
  capacity-<ctx>.svg    completed share of the capacity-only cells (counts only, no speed)
and memory-vs-context.svg once.
Cells listed in suspects.csv are not drawn. Native-interface engines are not drawn in speed charts.
Every chart carries the banner text of the phase (--banner).
"""
import argparse
import csv
import html
import math
from pathlib import Path

PALETTE = ['#1f77b4', '#d95f02', '#2ca02c', '#7b3294', '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22']
STREAMS = {'short-P1': 1, 'short-P4': 4, 'short-P8': 8, 'short-P16': 16, 'short-P32': 32}


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def nice_max(v):
    if not v or v <= 0:
        return 1.0
    e = 10 ** math.floor(math.log10(v))
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * e >= v:
            return m * e
    return 10 * e


def dash_attr(dash):
    return f'stroke-dasharray="{dash}"' if dash else ''


def fmt(v):
    if abs(v) >= 100 or v == int(v):
        return f'{v:.0f}'
    return f'{v:.2f}'.rstrip('0').rstrip('.')


class Chart:
    W, H = 820, 470
    L, R, T, B = 70, 190, 70, 70

    banner = ''

    def __init__(self, title, subtitle, xlabel, ylabel, xlog=False):
        self.title, self.subtitle, self.xlabel, self.ylabel, self.xlog = title, subtitle, xlabel, ylabel, xlog
        self.series = []        # (label, color, dash, [(x, y, filled, lo, hi)])
        self.bars = None        # (categories, [(label, color, [value or None])])
        self.notes = []
        self.hline = None

    def add(self, label, pts, dash=''):
        self.series.append((label, PALETTE[len(self.series) % len(PALETTE)], dash, pts))

    def render(self):
        pw, ph = self.W - self.L - self.R, self.H - self.T - self.B
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.W}" height="{self.H}" viewBox="0 0 {self.W} {self.H}" font-family="sans-serif" font-size="12">',
               '<rect width="100%" height="100%" fill="#ffffff"/>',
               f'<text x="{self.L}" y="26" font-size="16" font-weight="bold">{html.escape(self.title)}</text>',
               f'<text x="{self.L}" y="46" fill="#444">{html.escape(self.subtitle)}</text>']
        if self.banner:
            out.append(f'<text x="{self.L}" y="62" fill="#b00020" font-weight="bold" font-size="12">{html.escape(self.banner)}</text>')
        if self.bars:
            cats, groups = self.bars
            ymax = nice_max(max([v for _, _, vs in groups for v in vs if v is not None] + [self.hline or 0] + [0.0001]))
        else:
            ys = [p[4] if p[4] is not None else p[1] for s in self.series for p in s[3]] or [1]
            ymax = nice_max(max(ys + [self.hline or 0]))
            xs = [p[0] for s in self.series for p in s[3]] or [1]
            xmin, xmax = (min(xs), max(xs))
            if self.xlog:
                lo, hi = math.log10(xmin), math.log10(xmax)
                lo, hi = (lo - 0.1, hi + 0.1) if hi - lo < 1e-9 else (lo - 0.05, hi + 0.05)
                px = lambda x: self.L + (math.log10(x) - lo) / (hi - lo) * pw
            else:
                hi_x = xmax if xmax > 0 else 1
                px = lambda x: self.L + x / hi_x * pw
        py = lambda y: self.T + ph - y / ymax * ph
        for i in range(6):
            v = ymax * i / 5
            out.append(f'<line x1="{self.L}" x2="{self.L + pw}" y1="{py(v):.1f}" y2="{py(v):.1f}" stroke="#e5e5e5"/>')
            out.append(f'<text x="{self.L - 6}" y="{py(v) + 4:.1f}" text-anchor="end">{fmt(v)}</text>')
        out.append(f'<line x1="{self.L}" x2="{self.L}" y1="{self.T}" y2="{self.T + ph}" stroke="#333"/>')
        out.append(f'<line x1="{self.L}" x2="{self.L + pw}" y1="{self.T + ph}" y2="{self.T + ph}" stroke="#333"/>')
        out.append(f'<text x="{self.L + pw / 2}" y="{self.H - 30}" text-anchor="middle">{html.escape(self.xlabel)}</text>')
        out.append(f'<text transform="translate(18,{self.T + ph / 2}) rotate(-90)" text-anchor="middle">{html.escape(self.ylabel)}</text>')
        if self.hline is not None:
            out.append(f'<line x1="{self.L}" x2="{self.L + pw}" y1="{py(self.hline):.1f}" y2="{py(self.hline):.1f}" stroke="#999" stroke-dasharray="4 3"/>')
        if self.bars:
            n = len(cats)
            gw = pw / max(n, 1)
            k = max(len(groups), 1)
            bw = gw * 0.8 / k
            for ci, c in enumerate(cats):
                x0 = self.L + ci * gw + gw * 0.1
                out.append(f'<text x="{self.L + ci * gw + gw / 2:.1f}" y="{self.T + ph + 16}" text-anchor="middle" font-size="9">{html.escape(str(c))}</text>')
                for gi, (label, color, vs) in enumerate(groups):
                    v = vs[ci]
                    x = x0 + gi * bw
                    if v is None:
                        out.append(f'<text x="{x + bw / 2:.1f}" y="{py(0) - 4:.1f}" text-anchor="middle" fill="#777" font-size="10">n/a</text>')
                    else:
                        out.append(f'<rect x="{x:.1f}" y="{py(v):.1f}" width="{bw - 2:.1f}" height="{py(0) - py(v):.1f}" fill="{color}"/>')
                        if v == 0:
                            out.append(f'<text x="{x + bw / 2:.1f}" y="{py(0) - 4:.1f}" text-anchor="middle" fill="{color}" font-size="10">0</text>')
        else:
            ticks = sorted(set(xs))
            for x in ticks:
                out.append(f'<line x1="{px(x):.1f}" x2="{px(x):.1f}" y1="{self.T + ph}" y2="{self.T + ph + 4}" stroke="#333"/>')
                out.append(f'<text x="{px(x):.1f}" y="{self.T + ph + 18}" text-anchor="middle">{fmt(x)}</text>')
            for label, color, dash, pts in self.series:
                pts = sorted(pts)
                if len(pts) > 1:
                    d = ' '.join(f'{px(p[0]):.1f},{py(p[1]):.1f}' for p in pts)
                    out.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="2" {dash_attr(dash)}/>')
                for x, y, filled, elo, ehi in pts:
                    if elo is not None and ehi is not None:
                        out.append(f'<line x1="{px(x):.1f}" x2="{px(x):.1f}" y1="{py(elo):.1f}" y2="{py(ehi):.1f}" stroke="{color}"/>')
                    fill = color if filled else '#ffffff'
                    out.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="4.5" fill="{fill}" stroke="{color}" stroke-width="2"/>')
        labels = [(s[0], s[1], s[2]) for s in self.series] if not self.bars else [(g[0], g[1], '') for g in self.bars[1]]
        for i, (label, color, dash) in enumerate(labels):
            y = self.T + 14 + i * 18
            out.append(f'<line x1="{self.L + pw + 14}" x2="{self.L + pw + 36}" y1="{y - 4}" y2="{y - 4}" stroke="{color}" stroke-width="3" {dash_attr(dash)}/>')
            out.append(f'<text x="{self.L + pw + 42}" y="{y}" font-size="11">{html.escape(label)}</text>')
        for i, n in enumerate(self.notes):
            out.append(f'<text x="{self.L}" y="{self.H - 12 - 13 * (len(self.notes) - 1 - i)}" fill="#555" font-size="11">{html.escape(n)}</text>')
        out.append('</svg>')
        return '\n'.join(out)


# ---- data --------------------------------------------------------------------

BANNER = 'SMOKE PHASE: 1 rep per cell (n=1). Measurements only, no comparison or conclusion.'
ENGINE_COLOR = {'stock': '#1f77b4', 'localai': '#d95f02', 'ollama': '#2ca02c', 'strata': '#7b3294'}
ENGINE_NAME = {'stock': 'stock llama.cpp', 'localai': 'LocalAI', 'ollama': 'Ollama', 'strata': 'Strata (native)'}
RUN_DASH = {'off': '', 'A': '7 3', 'B': '2 3'}
RUN_NAME = {'off': 'no drafting', 'A': 'MTP', 'B': 'DFlash2'}
SPEED_ENGINES = ('stock', 'localai', 'ollama')
CAPACITY_RUNS = 'A'


def load(path):
    p = Path(path)
    if not p.exists():
        return []
    with open(p, newline='') as fh:
        return list(csv.DictReader(fh))


def kctx(ctx):
    n = int(ctx) // 1024
    return f'{n // 1024}m' if n >= 1024 else f'{n}k'


def series_keys(cells):
    seen = {(r['engine'], r['run']) for r in cells if r['status'] == 'ok'}
    order = [(e, r) for e in ENGINE_COLOR for r in ('off', 'A', 'B')]
    return [k for k in order if k in seen]


def points(cells, engine, run, xmap, ycol, bad, fn=None):
    pts = []
    for r in cells:
        if r['engine'] != engine or r['run'] != run or r['status'] != 'ok' or r['cell'] not in xmap:
            continue
        if (r['engine'], r['run'], r['ctx'], r['cell']) in bad:
            continue
        y = f(r[ycol])
        if y is None or y <= 0:
            continue
        pts.append((xmap[r['cell']], fn(y) if fn else y, True, None, None))
    return pts


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def add_series(ch, cells, engines, xmap, ycol, bad, fn=None, runs=('off', 'A', 'B')):
    for engine, run in series_keys(cells):
        if engine not in engines or run not in runs:
            continue
        pts = points(cells, engine, run, xmap, ycol, bad, fn)
        if pts:
            ch.series.append((f'{ENGINE_NAME[engine]}, {RUN_NAME[run]}', ENGINE_COLOR[engine], RUN_DASH[run], pts))


def make_chart(title, sub, xl, yl, banner, xlog=False):
    ch = Chart(title, sub, xl, yl, xlog=xlog)
    ch.banner = banner
    return ch


def make_all(data, out, banner=BANNER):
    cells = load(Path(data) / 'summary_cells.csv')
    reps = load(Path(data) / 'summary_reps.csv')
    bad = {(r['engine'], r['run'], r['ctx'], r['cell']) for r in load(Path(data) / 'suspects.csv')}
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    excl = 'Not drawn: Ollama short-request cells (suspect, see known-issues) and native-interface Strata (token IDs, no HTTP).'
    for ctx in sorted({int(r['ctx']) for r in cells}):
        rc = [r for r in cells if int(r['ctx']) == ctx]
        k = kctx(ctx)
        charts = []
        ch = make_chart(f'End-to-end throughput, context {k}', 'short requests (128 in, 128 out); output tokens over wall time, prefill wait included', 'streams (simultaneous requests)', 'output tokens per second', banner)
        add_series(ch, rc, ('stock', 'localai'), STREAMS, 'tok_s_med', bad)
        charts.append(('throughput', ch))
        ch = make_chart(f'Decode speed per stream, context {k}', 'short requests; 1000 / median time per output token (prefill wait excluded)', 'streams (simultaneous requests)', 'output tokens per second per stream', banner)
        add_series(ch, rc, ('stock', 'localai'), STREAMS, 'tpot_p50_ms_med', bad, fn=lambda v: 1000.0 / v)
        charts.append(('decode', ch))
        ch = make_chart(f'Time to first token, context {k}', 'short requests; median over the requests of one burst; client side', 'streams (simultaneous requests)', 'milliseconds', banner)
        add_series(ch, rc, ('stock', 'localai'), STREAMS, 'ttft_p50_ms_med', bad)
        charts.append(('ttft', ch))
        lengths = {r['cell']: f(r['prompt_tokens']) for r in rc if r['family'] in ('long', 'longctx') and f(r['prompt_tokens'])}
        ch = make_chart(f'Prefill speed, context {k}', 'server-reported prompt evaluation speed; one request alone in the server; no drafting', 'prompt tokens (log scale)', 'prompt tokens per second', banner, xlog=True)
        add_series(ch, rc, SPEED_ENGINES, lengths, 'prefill_tok_s_server_med', bad, runs=('off',))
        charts.append(('prefill', ch))
        for name, ch in charts:
            ch.notes = [excl if name != 'prefill' else 'Not drawn: native-interface Strata, and cells listed in known-issues.']
            if ch.series:
                written.append(save(ch, out / f'{name}-{k}.svg'))
        capcells = sorted({r['cell'] for r in rc if r['class'] == 'capacity-only'})
        groups, used = [], False
        for engine in ENGINE_COLOR:
            vals = []
            for c in capcells:
                m = next((r for r in rc if r['engine'] == engine and r['run'] == CAPACITY_RUNS and r['cell'] == c and r['status'] == 'ok'), None)
                v = 100 * f(m['completed_total']) / f(m['expected_total']) if m and f(m['expected_total']) else None
                used = used or v is not None
                vals.append(v)
            groups.append((ENGINE_NAME[engine] + ', MTP', ENGINE_COLOR[engine], vals))
        if used:
            ch = make_chart(f'Capacity-only cells, context {k}', 'completed requests as a share of offered requests; counts only', 'cell', 'completed (%)', banner)
            ch.bars = ([c.replace(f'-c{k}', '') for c in capcells], groups)
            ch.hline = 100
            ch.notes = ['n/a = not supported, failed to start or not run. The engines do unequal work here: no speed is compared.']
            written.append(save(ch, out / f'capacity-{k}.svg'))
    ch = make_chart('Peak host memory against context', 'highest host memory in use sampled during any cell (unified memory: GPU and CPU share it)', 'context per request (thousand tokens)', 'GiB', banner)
    for engine, run in series_keys(cells):
        pts = []
        for ctx in sorted({int(r['ctx']) for r in reps}):
            v = [f(r['mem_host_mib']) for r in reps if r['engine'] == engine and r['run'] == run and int(r['ctx']) == ctx and r['status'] == 'ok' and f(r['mem_host_mib'])]
            if v:
                pts.append((ctx / 1024, max(v) / 1024, True, None, None))
        if pts:
            ch.series.append((f'{ENGINE_NAME[engine]}, {RUN_NAME[run]}', ENGINE_COLOR[engine], RUN_DASH[run], pts))
    ch.notes = ['Slot counts differ between points (see the reports). Strata and Ollama size their own memory.']
    if ch.series:
        written.append(save(ch, out / 'memory-vs-context.svg'))
    return written


def save(chart, path):
    Path(path).write_text(chart.render())
    return str(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--banner', default=BANNER)
    a = ap.parse_args(argv)
    for p in make_all(a.data, a.out, a.banner):
        print(p)


if __name__ == '__main__':
    main()
