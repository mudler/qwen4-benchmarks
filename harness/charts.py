#!/usr/bin/env python3
"""SVG charts from the aggregate CSV files (standard library only).

  python3 charts.py --data DATA_DIR --out CHART_DIR

Reads summary-cells.csv, summary-reps.csv and suspects.csv from DATA_DIR. Writes, for every context that has data:
  throughput-<ctx>.svg  total text per second for all users (the wait for the first token is included)
  decode-<ctx>.svg      text per second for one user (the wait for the first token is excluded)
  ttft-<ctx>.svg        seconds to the first token
  prefill-<ctx>.svg     speed of reading a long prompt (single-request cells only)
  capacity-<ctx>.svg    requests finished under heavy load, as a share of requests sent (counts only)
and memory-vs-context.svg once.
Every chart has a plain title, the direction on the axis label, units, the phase banner and a legend below the plot.
CAPTIONS holds the one-sentence "How to read this" text; the report builder prints it under each chart.
Cells listed in suspects.csv are not drawn. Native-interface engines are not drawn in speed charts.
"""
import argparse
import csv
import html
import math
import textwrap
from pathlib import Path

W = 640
BANNER = 'SMOKE PHASE 1, UNMATCHED SETTINGS: 1 run per cell (n=1). Measurements only, no ranking and no conclusion.'
ENGINE_COLOR = {'stock': '#1f77b4', 'localai': '#d95f02', 'ollama': '#2ca02c', 'strata': '#7b3294'}
ENGINE_NAME = {'stock': 'stock llama.cpp', 'localai': 'LocalAI', 'ollama': 'Ollama', 'strata': 'Strata (native)'}
RUN_DASH = {'off': '', 'A': '7 3', 'B': '2 3'}
RUN_NAME = {'off': 'no drafting', 'A': 'MTP drafting', 'B': 'DFlash2 drafting'}
STREAMS = {'short-P1': 1, 'short-P4': 4, 'short-P8': 8, 'short-P16': 16, 'short-P32': 32}
SPEED_ENGINES = ('stock', 'localai', 'ollama')
CAPS = {
    'throughput': 'Each line is one engine and run. Higher means more text per second across all users together. The wait for the first word counts, so a slow start pulls the line down.',
    'decode': 'Each line is one engine and run. Higher means one user sees text arrive faster once it has started. More users share the machine, so the lines fall to the right.',
    'ttft': 'Each line is one engine and run. Lower means the first word appears sooner. Time to first token also holds the time spent reading the prompt.',
    'prefill': 'Each line is one engine, with no drafting. Higher means the server reads a long prompt faster. One request runs alone, so this is the pure reading speed.',
    'capacity': 'Each group of bars is one heavy-load test and each colour one engine. A full bar means every request finished. The engines do unequal work here, so this is a count of finished requests, not a speed comparison.',
    'memory': 'Each line is one engine and run. The height is the most host memory in use at any moment. Lower leaves more room. Slot counts differ between points.',
}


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


def fmt(v):
    if abs(v) >= 100 or v == int(v):
        return f'{v:.0f}'
    return f'{v:.2f}'.rstrip('0').rstrip('.')


def esc(s):
    return html.escape(s, quote=False)


class Chart:
    L, R, B0 = 62, 22, 50

    def __init__(self, title, subtitle, xlabel, ylabel, banner, xlog=False):
        self.title, self.subtitle, self.xlabel, self.ylabel, self.banner, self.xlog = title, subtitle, xlabel, ylabel, banner, xlog
        self.series = []        # (label, color, dash, [(x, y)])
        self.bars = None        # (categories, [(label, color, [value or None])])
        self.notes = []
        self.hline = None

    def render(self):
        head = []
        y = 24
        for line in textwrap.wrap(self.title, 62):
            head.append(f'<text x="{self.L - 40}" y="{y}" font-size="17" font-weight="bold">{esc(line)}</text>')
            y += 22
        for line in textwrap.wrap(self.subtitle, 84):
            head.append(f'<text x="{self.L - 40}" y="{y}" font-size="12" fill="#444">{esc(line)}</text>')
            y += 16
        for line in textwrap.wrap(self.banner, 84):
            head.append(f'<text x="{self.L - 40}" y="{y}" font-size="12" font-weight="bold" fill="#b00020">{esc(line)}</text>')
            y += 16
        T = y + 10
        PW, PH = W - self.L - self.R, 270
        out_plot = []
        py = None
        if self.bars:
            cats, groups = self.bars
            ymax = nice_max(max([v for _, _, vs in groups for v in vs if v is not None] + [self.hline or 0, 0.0001]))
        else:
            ys = [p[1] for s in self.series for p in s[3]] or [1]
            ymax = nice_max(max(ys + [self.hline or 0]))
            xs = [p[0] for s in self.series for p in s[3]] or [1]
            xmin, xmax = min(xs), max(xs)
            if self.xlog:
                lo, hi = math.log10(xmin), math.log10(xmax)
                lo, hi = (lo - 0.1, hi + 0.1) if hi - lo < 1e-9 else (lo - 0.05, hi + 0.05)
                px = lambda x: self.L + (math.log10(x) - lo) / (hi - lo) * PW
            else:
                px = lambda x: self.L + x / (xmax if xmax > 0 else 1) * PW
        py = lambda v: T + PH - v / ymax * PH
        for i in range(6):
            v = ymax * i / 5
            out_plot.append(f'<line x1="{self.L}" x2="{self.L + PW}" y1="{py(v):.1f}" y2="{py(v):.1f}" stroke="#e5e5e5"/>')
            out_plot.append(f'<text x="{self.L - 6}" y="{py(v) + 4:.1f}" text-anchor="end" font-size="12">{fmt(v)}</text>')
        out_plot.append(f'<line x1="{self.L}" x2="{self.L}" y1="{T}" y2="{T + PH}" stroke="#333"/>')
        out_plot.append(f'<line x1="{self.L}" x2="{self.L + PW}" y1="{T + PH}" y2="{T + PH}" stroke="#333"/>')
        if self.hline is not None:
            out_plot.append(f'<line x1="{self.L}" x2="{self.L + PW}" y1="{py(self.hline):.1f}" y2="{py(self.hline):.1f}" stroke="#999" stroke-dasharray="4 3"/>')
        if self.bars:
            n = len(cats)
            gw = PW / max(n, 1)
            bw = gw * 0.84 / max(len(groups), 1)
            for ci, c in enumerate(cats):
                cx = self.L + ci * gw + gw / 2
                # label rotated so that it does not overlap on a narrow screen
                out_plot.append(f'<text transform="translate({cx:.1f},{T + PH + 12}) rotate(-35)" text-anchor="end" font-size="11">{esc(str(c))}</text>')
                for gi, (label, color, vs) in enumerate(groups):
                    v = vs[ci]
                    x = self.L + ci * gw + gw * 0.08 + gi * bw
                    if v is None:
                        out_plot.append(f'<text transform="translate({x + bw / 2:.1f},{py(0) - 4:.1f}) rotate(-90)" font-size="9" fill="#777">n/a</text>')
                    else:
                        out_plot.append(f'<rect x="{x:.1f}" y="{py(v):.1f}" width="{bw - 1.5:.1f}" height="{py(0) - py(v):.1f}" fill="{color}"/>')
                        if v == 0:
                            out_plot.append(f'<text x="{x + bw / 2:.1f}" y="{py(0) - 4:.1f}" text-anchor="middle" fill="{color}" font-size="10">0</text>')
            xaxis_pad = 62
        else:
            for x in sorted(set(xs)):
                out_plot.append(f'<line x1="{px(x):.1f}" x2="{px(x):.1f}" y1="{T + PH}" y2="{T + PH + 4}" stroke="#333"/>')
                out_plot.append(f'<text x="{px(x):.1f}" y="{T + PH + 18}" text-anchor="middle" font-size="12">{fmt(x)}</text>')
            for label, color, dash, pts in self.series:
                pts = sorted(pts)
                da = f'stroke-dasharray="{dash}"' if dash else ''
                if len(pts) > 1:
                    out_plot.append(f'<polyline points="{" ".join(f"{px(p[0]):.1f},{py(p[1]):.1f}" for p in pts)}" fill="none" stroke="{color}" stroke-width="2.5" {da}/>')
                for p in pts:
                    out_plot.append(f'<circle cx="{px(p[0]):.1f}" cy="{py(p[1]):.1f}" r="4.5" fill="{color}"/>')
            xaxis_pad = 22
        base = T + PH + xaxis_pad
        out = [f'<text x="{self.L + PW / 2:.0f}" y="{base + 14}" text-anchor="middle" font-size="12">{esc(self.xlabel)}</text>',
               f'<text transform="translate(14,{T + PH / 2:.0f}) rotate(-90)" text-anchor="middle" font-size="12">{esc(self.ylabel)}</text>']
        y = base + 38
        labels = [(s[0], s[1], s[2]) for s in self.series] if not self.bars else [(g[0], g[1], '') for g in self.bars[1]]
        out.append(f'<text x="{self.L - 40}" y="{y}" font-size="12" font-weight="bold">Legend</text>')
        y += 16
        col = (W - 20) / 2
        for i, (label, color, dash) in enumerate(labels):
            x0 = self.L - 40 + (i % 2) * col
            yy = y + (i // 2) * 18
            da = f'stroke-dasharray="{dash}"' if dash else ''
            out.append(f'<line x1="{x0:.0f}" x2="{x0 + 26:.0f}" y1="{yy - 4}" y2="{yy - 4}" stroke="{color}" stroke-width="3" {da}/>')
            out.append(f'<text x="{x0 + 32:.0f}" y="{yy}" font-size="12">{esc(label)}</text>')
        y += ((len(labels) + 1) // 2) * 18 + 8
        for note in self.notes:
            for line in textwrap.wrap(note, 88):
                out.append(f'<text x="{self.L - 40}" y="{y}" font-size="11" fill="#555">{esc(line)}</text>')
                y += 14
        H = y + 6
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="sans-serif">',
               '<rect width="100%" height="100%" fill="#ffffff"/>'] + head + out_plot + out + ['</svg>']
        return '\n'.join(svg)


# ---- data --------------------------------------------------------------------

def load(path):
    p = Path(path)
    if not p.exists():
        return []
    with open(p, newline='') as fh:
        return list(csv.DictReader(fh))


# Cells that stay out of every public table and chart. LocalAI at 200K and 400K tokens was measured once, on a build far
# behind master, and current master does not reproduce it. Its first-token time and the figures derived from it are
# under re-measurement. The raw files keep the measurements.
REMEASURE_CELLS = ('longctx-200k', 'longctx-400k')
REMEASURE_METRICS = ('ttft', 'prefill', 'e2e')
REMEASURE_TEXT = 'under re-measurement'


def under_remeasurement(row, metric):
    return row['engine'] == 'localai' and row['cell'] in REMEASURE_CELLS and metric in REMEASURE_METRICS


def unfinished_long_cells(cells):
    """(ctx, cell) of 512K and 1M long-prompt cells that at least one engine and run did not finish."""
    return {(r['ctx'], r['cell']) for r in cells
            if r['family'] == 'longctx' and r['status'] == 'missing' and int(r['ctx']) >= 524288}


def kctx(ctx):
    n = int(ctx) // 1024
    return f'{n // 1024}m' if n >= 1024 else f'{n}k'


def series_keys(cells):
    seen = {(r['engine'], r['run']) for r in cells if r['status'] == 'ok'}
    return [(e, r) for e in ENGINE_COLOR for r in ('off', 'A', 'B') if (e, r) in seen]


def add_series(ch, cells, engines, xmap, ycol, bad, fn=None, runs=('off', 'A', 'B')):
    for engine, run in series_keys(cells):
        if engine not in engines or run not in runs:
            continue
        pts = []
        for r in cells:
            if r['engine'] != engine or r['run'] != run or r['status'] != 'ok' or r['cell'] not in xmap:
                continue
            if (r['engine'], r['run'], r['ctx'], r['cell']) in bad:
                continue
            y = f(r[ycol])
            if y is None or y <= 0:
                continue
            pts.append((xmap[r['cell']], fn(y) if fn else y))
        if pts:
            ch.series.append((f'{ENGINE_NAME[engine]}, {RUN_NAME[run]}', ENGINE_COLOR[engine], RUN_DASH[run], pts))


def make_all(data, out, banner=BANNER):
    cells = load(Path(data) / 'summary-cells.csv')
    reps = load(Path(data) / 'summary-reps.csv')
    bad = {(r['engine'], r['run'], r['ctx'], r['cell']) for r in load(Path(data) / 'suspects.csv')}
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    excl = 'Not drawn: Ollama short cells (suspect, see known issues) and native-interface Strata (token IDs, no HTTP). One measurement per point.'
    for ctx in sorted({int(r['ctx']) for r in cells}):
        rc = [r for r in cells if int(r['ctx']) == ctx]
        k = kctx(ctx)
        specs = []
        ch = Chart('Total text per second for all users (higher is better)', f'Short requests, 128 words in and 128 out. Server limit {k} tokens per request.', 'users asking at the same time (streams)', 'output tokens per second, higher is better', banner)
        add_series(ch, rc, ('stock', 'localai'), STREAMS, 'tok_s_med', bad)
        specs.append(('throughput', ch, excl))
        ch = Chart('How fast one user gets text (higher is better)', f'Short requests. Speed after the first word. Server limit {k} tokens per request.', 'users asking at the same time (streams)', 'tokens per second per user, higher is better', banner)
        add_series(ch, rc, ('stock', 'localai'), STREAMS, 'tpot_p50_ms_med', bad, fn=lambda v: 1000.0 / v)
        specs.append(('decode', ch, excl))
        ch = Chart('Wait for the first word (lower is better)', f'Short requests. Server limit {k} tokens per request.', 'users asking at the same time (streams)', 'seconds to first token, lower is better', banner)
        add_series(ch, rc, ('stock', 'localai'), STREAMS, 'ttft_p50_ms_med', bad, fn=lambda v: v / 1000.0)
        specs.append(('ttft', ch, excl))
        hidden = {(r['engine'], r['run'], r['ctx'], r['cell']) for r in rc if under_remeasurement(r, 'prefill')}
        skip = {cell for c, cell in unfinished_long_cells(rc) if c == str(ctx)}
        lengths = {r['cell']: f(r['prompt_tokens']) for r in rc if r['family'] in ('long', 'longctx') and f(r['prompt_tokens']) and r['cell'] not in skip}
        ch = Chart('How fast a long prompt is read (higher is better)', f'One request alone, no drafting. Server limit {k} tokens per request.', 'prompt length (tokens, log scale)', 'prompt tokens per second, higher is better', banner, xlog=True)
        add_series(ch, rc, SPEED_ENGINES, lengths, 'prefill_tok_s_server_med', bad | hidden, runs=('off',))
        specs.append(('prefill', ch, 'Speed as reported by the server. Not drawn: native-interface Strata and cells listed in known issues.'))
        for name, ch, note in specs:
            ch.notes = [note]
            if ch.series:
                written.append(save(ch, out / f'{name}-{k}.svg'))
        capcells = sorted({r['cell'] for r in rc if r['class'] == 'capacity-only'})
        groups, used = [], False
        for engine in ENGINE_COLOR:
            vals = []
            for c in capcells:
                m = next((r for r in rc if r['engine'] == engine and r['run'] == 'A' and r['cell'] == c and r['status'] == 'ok'), None)
                v = 100 * f(m['completed_total']) / f(m['expected_total']) if m and f(m['expected_total']) else None
                used = used or v is not None
                vals.append(v)
            groups.append((ENGINE_NAME[engine] + ', MTP drafting', ENGINE_COLOR[engine], vals))
        if used:
            ch = Chart('Requests finished under heavy load (higher is better)', f'Heavy-load tests, capacity-only. Server limit {k} tokens per request.', 'heavy-load test', 'requests finished out of requests sent (%), higher is better', banner)
            ch.bars = ([c.replace(f'-c{k}', '') for c in capcells], groups)
            ch.hline = 100
            ch.notes = ['Capacity-only: the engines do unequal work, so this is not a speed comparison. n/a means not supported, failed to start or not run yet. A bar of 0 means no request finished.']
            written.append(save(ch, out / f'capacity-{k}.svg'))
    ch = Chart('Memory in use at the peak (lower leaves more room)', 'Highest host memory in use during any test. CPU and GPU share it.', 'largest request the server accepts (thousand tokens)', 'GiB of host memory, lower leaves more room', banner)
    for engine, run in series_keys(cells):
        pts = []
        for ctx in sorted({int(r['ctx']) for r in reps}):
            v = [f(r['mem_host_mib']) for r in reps if r['engine'] == engine and r['run'] == run and int(r['ctx']) == ctx and r['status'] == 'ok' and f(r['mem_host_mib'])]
            if v:
                pts.append((ctx / 1024, max(v) / 1024))
        if pts:
            ch.series.append((f'{ENGINE_NAME[engine]}, {RUN_NAME[run]}', ENGINE_COLOR[engine], RUN_DASH[run], pts))
    ch.notes = ['Slot counts differ between points (see the reports). Ollama and Strata size their own memory.']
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
