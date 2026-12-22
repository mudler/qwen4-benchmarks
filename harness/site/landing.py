"""Landing page: headline cards and engine charts built from the latest numbers only.

Everything is rendered as static HTML. The page script only switches the hardware panel and the theme.
Rules enforced here, and checked in test_landing.py:
- LocalAI numbers come from the measured release comparison only. A card without one shows "Pending".
- A cell that is unfinished or unsound never reaches the page.
- Every number sits next to its card, build pin, repeat count, and a link to the raw data.
"""
from html import escape

import current
from drafting import DEVICES, ENGINES

ORDER = ('gb10', 'rtx5090', 'pro6000', 'thor')
NAMES = {**DEVICES, 'pro6000': 'RTX PRO 6000'}
ENGINE_ORDER = ('localai', 'stock', 'ollama', 'polystrata', 'strata', 'basalt')
WEIGHTS = {'localai': 'APEX', 'stock': 'APEX', 'ollama': 'APEX', 'polystrata': 'APEX',
           'strata': 'Balanced weights, not APEX', 'basalt': 'Its own NVFP4 quant, not APEX'}
MODES = {'auto': 'Auto', 'off': 'Off', 'mtp': 'MTP'}
# (id, title, unit, field, prompt tokens, streams, higher is better)
CHARTS = (
    ('decode', 'Generating, one stream', 'tokens/s per stream', 'decode_tps', 512, 1, True),
    ('streams8', 'Eight streams together', 'total tokens/s', 'throughput_tps', 512, 8, True),
    ('read4k', 'Reading a 4K prompt', 'input tokens/s', 'prefill_tps', 4096, 1, True),
    ('read16k', 'Reading a 16K prompt', 'input tokens/s', 'prefill_tps', 16384, 1, True),
    ('first', 'First token, 512-token prompt', 'milliseconds', 'ttft_ms', 512, 1, False),
)
RELEASE_FIELD = {'decode_tps': 'decode_tps', 'throughput_tps': 'aggregate_tps',
                 'prefill_tps': 'prefill_tps', 'ttft_ms': 'ttft_ms'}
LONG_CONTEXT_REPORT = 'history'
# RTX 5090 caveat: LocalAI cells that wait on disk reads of the per-layer embedding table.
DISK_BOUND = {'prefill_tps', 'throughput_tps', 'ttft_ms'}
DISK_MARK = '<sup class="mark" title="Limited by disk reads, see the note above">\u2020</sup>'
CAVEAT = {
    'rtx5090': (
        '<aside class="caveat" role="note" aria-label="Read the RTX 5090 numbers with this in mind">'
        '<p><strong>Read the LocalAI numbers on this card with care.</strong> The table marks the affected cells with \u2020. '
        'The benchmark host has 23 GiB of RAM. The model file is 35 GiB. '
        'The per-layer embedding table, about 11 GiB, stays in host memory. '
        'By default LocalAI maps this table lazily from disk, page by page, '
        'and on this host every new prompt reads its rows from disk. '
        'The LocalAI cells for reading a 4K prompt, reading a 16K prompt, first token and eight streams '
        'are limited by disk reads, not by the GPU. '
        'The llama.cpp cells were measured with the table resident in memory.</p>'
        '<p>With the same placement the two engines are equal. '
        'Reading a 4K prompt: llama.cpp 12,237 and LocalAI 12,402 input tokens/s. '
        'Reading a 16K prompt: 13,659 and 13,691. '
        'Both with the table resident, from the <a href="extended.html#rtx5090-apex-i-balanced-v2-ple-ram-completions">extended report</a>. '
        'Generating on one stream is not affected: 225.7 and 225.0 tokens/s. '
        'The GB10 cells are not affected, because the GPU and the host share memory. '
        'We plan to measure again with equal placement and replace the affected cells.</p>'
        '</aside>'),
}

def _table(label, head, rows, note):
    cells = ''.join(f'<th scope="col">{h}</th>' for h in head)
    body = ''.join('<tr><th scope="row">' + r[0] + '</th>' + ''.join(f'<td>{c}</td>' for c in r[1:]) + '</tr>' for r in rows)
    return (f'<div class="scroll" tabindex="0" role="region" aria-label="{label}">'
            f'<table class="changes"><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table></div>'
            f'<p class="small">{note}</p>')


# Extra measurements shown under a card's engine table. Plain llama-server runs, not the release harness.
EXTRA = {
    'rtx5090': (
        '<h3 class="sub" id="defaults-rtx5090">New default patches, RTX 5090</h3>'
        '<p>LocalAI now turns three speed patches on by default for this card: int8 dense matrix products, '
        'fused glue operations, and the faster gated delta net kernel '
        '(<a href="https://github.com/mudler/LocalAI/commit/a0a46d5b74">a0a46d5b74</a>). '
        'The two tables below were measured on a plain llama-server with the same model file, '
        'not with the release harness, so they do not replace the cells above. '
        'The int8 and gated delta net kernels are not bit-exact: on a 4,096-token prompt the KL divergence is 0.0266 and 0.0210, '
        'and the top token is the same in 96.2% and 96.1% of positions. The glue fusions give identical output.</p>'
        + _table('Default patches against all patches off',
                 ('Input tokens per second', 'All patches off', 'New default', 'Change'),
                 (('4K prompt, 3 alternated rounds', '8,703 · 8,805 · 8,493', '9,860 · 9,924 · 10,107', '+13.3% · +12.7% · +19.0%'),
                  ('16K prompt, 3 alternated rounds', '13,553 · 13,572 · 13,499', '15,752 · 15,730 · 15,762', '+16.2% · +15.9% · +16.8%')),
                 'Generating, new default against all off, same three rounds: one stream -0.4%, -1.3%, +0.1%; '
                 'eight streams -0.2%, +2.8%, +4.1%.')
        + '<p>Same weights and placement for both engines, the per-layer embedding table resident in memory, medians of 3 alternated rounds. '
          'LocalAI ran before the new defaults, so int8, glue and the delta net kernel were off.</p>'
        + _table('LocalAI against llama.cpp with the table resident',
                 ('Measure', 'LocalAI', 'llama.cpp'),
                 (('4K prompt, input tokens/s', '10,111', '11,075'),
                  ('16K prompt, input tokens/s', '12,657', '12,482'),
                  ('First token, 512 in', '113 ms', '94 ms'),
                  ('Eight streams, total tokens/s', '321 to 429', 'about 500'),
                  ('One stream generating, tokens/s', '190 to 205', 'about 224')),
                 'With the table mapped lazily from disk instead, the same LocalAI build read a 4K prompt at 925 input tokens/s, '
                 'a 16K prompt at 1,910, and the first token took 734 ms. '
                 'We have not yet re-run the full engine table above with the new defaults.')),
    'gb10': (
        '<h3 class="sub" id="draftoff-gb10">Drafting off, LocalAI against Basalt, GB10</h3>'
        '<aside class="caveat" role="note" aria-label="The weights differ">'
        '<p><strong>The weights differ.</strong> LocalAI ran the APEX GGUF file. '
        'Basalt v0.8.0 ran its own NVFP4 pack. The two files have different sizes and different quantization, '
        'so this row does not compare the engines on the same weights.</p></aside>'
        + _table('Generation speed with drafting off',
                 ('Engine', 'Weights', 'Round 1', 'Round 2', 'Round 3'),
                 (('LocalAI', 'APEX GGUF', '64.1', '64.7', '63.9'),
                  ('Basalt v0.8.0', 'NVFP4 pack', '59.8', '59.6', '59.6')),
                 'Output tokens per second on one stream, mean of 5 prompts per round (256 output tokens each, greedy), '
                 'drafting off in both engines, three alternated rounds on one machine. '
                 'LocalAI was a llama-server build on llama.cpp 467be7e2. '
                 'This workload differs from the table above, which uses 512 input and 128 output tokens.')
        + '<h3 class="sub" id="basalt-1222-gb10">LocalAI master against Basalt, GB10, 22 December 2026</h3>'
        '<p>Both engines ran with drafting off and plain decode. '
        'LocalAI was <a href="https://github.com/mudler/LocalAI/commit/4c9b4b9ece">4c9b4b9ece</a> '
        'with the bundled llama.cpp pin 80ca635e13, default options, 8 slots, 98,304 context tokens, f16 KV cache. '
        'Basalt was main at c9873e392d, started with drafting off, f16 KV cache and a 32,768-token context. '
        'Basalt is ahead on long prompts and on one-stream and eight-stream decode, and level at four streams. '
        'LocalAI is ahead on the first token of 512-token prompts.</p>'
        + _table('First token, LocalAI master against Basalt',
                 ('First token', 'LocalAI 4c9b4b9ece', 'Basalt c9873e392d', 'Result'),
                 (('4K prompt (4,096 tokens)', '1.248 s [1.238-1.260]', '0.674 s [0.651-0.700]', 'Basalt 1.85x faster'),
                  ('16K prompt (16,384 tokens)', '4.941 s [4.926-4.964]', '2.445 s [2.403-2.477]', 'Basalt 2.02x faster'),
                  ('512-token prompt, 1 stream', '0.258 s [0.252-0.265]', '0.303 s [0.291-0.314]', 'LocalAI 15% faster'),
                  ('512-token prompts, 4 streams, last first token', '0.754 s [0.741-0.769]', '1.083 s [1.007-1.151]', 'LocalAI 30% faster'),
                  ('512-token prompts, 8 streams, last first token', '1.665 s [1.653-1.690]', '2.094 s [2.032-2.156]', 'LocalAI 20% faster')),
                 'Time from sending the request to the first streamed message, median of 10 requests with [min-max]. '
                 'The 4K and 16K cells ask for one output token.')
        + _table('Decode speed per stream, LocalAI master against Basalt',
                 ('Streams', 'Steady step: LocalAI', 'Steady step: Basalt', 'Basalt ahead', 'Whole request: LocalAI', 'Whole request: Basalt', 'Basalt ahead'),
                 (('1', '58.12 [57.77-58.62]', '62.91 [62.03-63.86]', '+8.2%', '57.3 [56.7-58.0]', '62.6 [62.0-63.5]', '+9.2%'),
                  ('4', '36.07 [35.72-36.28]', '37.78 [37.43-37.92]', '+4.7%', '35.8 [35.6-36.1]', '36.2 [34.6-38.0]', '+1.1%, inside the spread'),
                  ('8', '25.37 [24.87-25.92]', '28.94 [28.88-29.05]', '+14.1%', '24.9 [24.5-25.5]', '28.1 [27.1-28.2]', '+12.9%')),
                 'Output tokens per second per stream, median of 10 requests with [min-max]. '
                 'Each request has a 512-token prompt and 128 output tokens. '
                 'Steady step is 1 divided by the median time between two consecutive tokens of the stream that started last, '
                 'counted only while all streams are generating. It is the speed a user sees while the text streams. '
                 'Whole request is the tokens after the first one divided by the time from the first to the last token of each stream, averaged over the streams. '
                 'It also counts the delay between the first tokens of different streams. '
                 'Basalt starts its streams one after another: the first tokens of the streams were a median 0.78 s apart at 4 streams and 1.80 s apart at 8, '
                 'against under 0.2 s for LocalAI. That delay lowers Basalt in the whole-request columns, so the steady step shows the decode speed better. '
                 'The wait before the text starts is in the first-token table above. '
                 'Total tokens/s at 8 streams while all streams decode: LocalAI 200.2, Basalt 232.4 (+16%). '
                 'The 99th percentile gap between streamed messages at 8 streams was 49.3 ms for LocalAI and 38.3 ms for Basalt.')
        + _table('One-stream decode, GPU trace',
                 ('Per generated token', 'LocalAI 4c9b4b9ece', 'Basalt c9873e392d', 'Basalt v0.10.0'),
                 (('GPU kernels', '2,333', '799', '799'),
                  ('GPU busy time', '16.19 ms', '15.44 ms', '15.45 ms'),
                  ('Idle gap before the token', '1.06 ms', '1.02 ms', '1.01 ms'),
                  ('Token period', '17.40 ms', '16.54 ms', '16.54 ms')),
                 'From one profiler trace per engine: the steady-state tokens of one 128-token request '
                 '(126 for LocalAI, 128 for each Basalt build). '
                 'LocalAI launches 2.9 times as many kernels and its GPU busy time per token is 5% longer. '
                 'Basalt v0.10.0 gave the same first-token times in the trace as main: '
                 '0.674 and 0.650 s at 4K, 2.459 and 2.480 s at 16K. It was traced, not part of the five-round runs above.')
        + '<h3 class="sub" id="basalt-1222-method">How this comparison was measured</h3>'
        '<ul>'
        '<li>Five rounds. Each round started a fresh server for each engine, and the order of the engines alternated between rounds. '
        'Each cell had one warm-up request and two measured requests per round: 10 measured requests per cell and engine.</li>'
        '<li>Decode speed is shown with two definitions: steady step and whole request, as described under the decode table.</li>'
        '<li>One Python client sent the same prompts to both engines. Each request used a unique text and exact token counts, with greedy sampling, '
        'streaming, and no prompt cache. Basalt reported 4,096 and 16,384 prompt tokens for the two long prompts.</li>'
        '<li>LocalAI weights: the public NVFP4 GGUF pair (file hashes beginning ce64db89 and e9973c96), read through the LocalAI llama.cpp backend (grpc-server built for sm_121a). '
        'Basalt weights: the pack Basalt converted from the public Qwen4-35B-A3B NVFP4 checkpoint, checked against its source hashes. '
        'Both engines read the same source model through different files. We did not compare logits, so the NVFP4 numerics of the two engines are not shown to match.</li>'
        '<li>The GPU ran with a reduced clock cap on a fixed value. The streaming multiprocessor clock read 2,184 to 2,190 MHz in every one-second sample of every run '
        '(799 samples), against a maximum of 3,003 MHz. Both engines ran on the same NVIDIA GB10 (DGX Spark class) under the same cap, in one job, driver 580.173.02, CUDA 13.0. '
        'The ratios between the engines are therefore comparable, but the absolute times are slower than on an uncapped system, especially for compute-bound prompt work. '
        'Numbers measured at stock clocks, here or in other projects, are not directly comparable with these.</li>'
        '<li>Not measured: drafting (multi-token prediction and DFlash), Basalt with an int8 KV cache, profiler traces at 4 and 8 streams '
        '(the decode rates have no kernel-level explanation), and any other GPU. Stock llama.cpp was not part of this run.</li>'
        '<li>The prompt gap is per token, not an effect of long context: the 4K and 16K kernel profiles show the same ratios. '
        'At 16K, LocalAI launched 23,556 kernels totalling 4,702 ms against 4,241 kernels and 2,163 ms for Basalt.</li>'
        '</ul>'),
}


def number(value, field):
    if field == 'ttft_ms':
        return f'{value:,.0f}'
    return f'{value:,.0f}' if value >= 1000 else f'{value:,.1f}'


def percent(new, old):
    return f'{100 * (new / old - 1):+.1f}%'


class Landing:
    def __init__(self, data, latest, links):
        self.data = data
        self.latest = latest
        self.links = links  # name -> URL for raw data
        self.pairs = current.pairs(data)
        self.sha = data['master_sha'][:8]
        self.release = data['release']

    # Values -----------------------------------------------------------
    def master(self, gpu, n, p, field):
        item = self.latest.get(f'current/{gpu}/APEX/{n}/{p}/localai/auto')
        if item and item['valid'] and field in item:
            return item[field]
        return None

    def baseline(self, gpu, n, p, field):
        row = self.pairs.get((NAMES[gpu], 'apex', n, p), {}).get('release')
        value = row and row.get(RELEASE_FIELD[field])
        return value if value and not row['cached_input_tokens'] else None

    def other(self, gpu, n, p, engine, mode, field):
        item = self.latest.get(f'current/{gpu}/APEX/{n}/{p}/{engine}/{mode}')
        if item is None:
            return 'missing'
        if not item['valid']:
            return 'excluded'
        return item[field] if field in item else 'missing'

    def measured(self, gpu):
        return self.master(gpu, 512, 1, 'decode_tps') is not None

    # Cards ------------------------------------------------------------
    def card(self, gpu, title, field, n, p, unit, higher=True):
        name = NAMES[gpu]
        what = f'{n:,} in, {p} stream' + ('s' if p > 1 else '')
        new = self.master(gpu, n, p, field)
        old = self.baseline(gpu, n, p, field)
        if new is not None and old:
            change = percent(new[0], old)
            good = (new[0] > old) == higher
            line = (f'<span class="{"up" if good else "down"}">{change}</span> '
                    f'against {self.release} ({number(old, field)})')
            big = number(new[0], field)
            build = (f'LocalAI <a href="{self.links["commit"]}">{self.sha}</a> · {self.release} baseline · '
                     '6 warm bursts on each of 2 launches')
            raw = self.links['release']
        else:
            stock = self.other(gpu, n, p, 'stock', 'mtp', field)
            big = 'Pending'
            line = ('LocalAI is under re-measurement on this card.'
                    + (f' llama.cpp with MTP: {number(stock[0], field)}{" ms" if field == "ttft_ms" else ""}.' if isinstance(stock, list) else ''))
            build = 'Other engines: 3 repeats · 14 Dec 2026'
            raw = self.links[gpu] if gpu in self.links else self.links['release']
        if gpu == 'pro6000':
            big, line, build, raw = 'Not run', 'No engine comparison exists for this card yet.', 'No data', self.links['pro6000']
        unit_html = '' if big in ('Pending', 'Not run') else f'<small>{unit}</small>'
        return (f'<article class="card"><h3>{title}</h3><p class="big{" muted" if unit_html == "" else ""}">{big}{unit_html}</p>'
                f'<p class="delta">{line}</p>'
                f'<p class="meta">{escape(name)} · {what} · {build} · <a href="{raw}">Raw data</a></p></article>')

    def long_context(self, gpu):
        if gpu != 'gb10':
            return ('<article class="card"><h3>Long context</h3><p class="big muted">Not run</p>'
                    f'<p class="delta">No long-context run on {escape(NAMES[gpu])}.</p>'
                    '<p class="meta">Long-context runs exist on GB10 only.</p></article>')
        return ('<article class="card"><h3>Long context</h3><p class="big">256K<small>tokens of context</small></p>'
                '<p class="delta">Largest size where all four engines tested finished their runs. '
                '512K and 1M stay hidden until every engine finishes.</p>'
                f'<p class="meta">GB10 · 1 run per cell, unmatched server settings · '
                f'<a href="{self.links["history"]}">Build hashes</a> · <a href="{self.links["long"]}">Raw data</a></p></article>')

    def drafting(self, gpu):
        off = self.other(gpu, 512, 1, 'stock', 'off', 'decode_tps')
        mtp = self.other(gpu, 512, 1, 'stock', 'mtp', 'decode_tps')
        auto = self.master(gpu, 512, 1, 'decode_tps')
        if not (isinstance(off, list) and isinstance(mtp, list)):
            return ('<article class="card"><h3>Drafting gain</h3><p class="big muted">Not run</p>'
                    f'<p class="delta">No drafting comparison on {escape(NAMES[gpu])}.</p>'
                    f'<p class="meta">{escape(NAMES[gpu])} · <a href="{self.links["pro6000"]}">Raw data</a></p></article>')
        extra = ''
        if auto:
            extra = f' LocalAI picks drafting on its own and reached {number(auto[0], "decode_tps")}.'
        return ('<article class="card"><h3>Drafting gain</h3>'
                f'<p class="big">{percent(mtp[0], off[0])}<small>decode, MTP on vs off</small></p>'
                f'<p class="delta">llama.cpp, same weights: {number(off[0], "decode_tps")} off, '
                f'{number(mtp[0], "decode_tps")} with MTP.{extra}</p>'
                f'<p class="meta">{escape(NAMES[gpu])} · 512 in, 1 stream · 3 repeats · 14 Dec 2026 · '
                f'<a href="{self.links.get(gpu, self.links["release"])}">Raw data</a></p></article>')

    def cards(self, gpu):
        parts = [
            self.card(gpu, 'Reading prompts', 'prefill_tps', 4096, 1, 'input tokens/s'),
            self.card(gpu, 'Generating', 'decode_tps', 512, 1, 'tokens/s'),
            self.card(gpu, 'Eight streams', 'throughput_tps', 512, 8, 'tokens/s together'),
            self.card(gpu, 'First token', 'ttft_ms', 512, 1, 'ms', higher=False),
            self.long_context(gpu),
            self.drafting(gpu),
        ]
        return '<div class="cards">' + ''.join(parts) + '</div>'

    # Charts -----------------------------------------------------------
    def groups(self, gpu, field, n, p):
        """Rows for one chart: (engine, [(label, value or reason, css)])."""
        result = []
        for engine in ENGINE_ORDER:
            bars = []
            if engine == 'localai':
                new = self.master(gpu, n, p, field)
                old = self.baseline(gpu, n, p, field)
                if new is not None:
                    bars.append(('Current', new, 'cur'))
                    if old:
                        bars.append((self.release, [old, old, old], 'rel'))
                else:
                    bars.append(('Current', 'pending', 'cur'))
            else:
                for mode in ('mtp', 'off'):
                    bars.append((MODES[mode], self.other(gpu, n, p, engine, mode, field), mode))
            if engine == 'basalt' and all(isinstance(v, str) for _, v, _ in bars):
                continue  # Basalt does not run on this card.
            result.append((engine, bars))
        return result

    def chart(self, gpu, spec):
        key, title, unit, field, n, p, higher = spec
        groups = self.groups(gpu, field, n, p)
        values = [v[0] for _, bars in groups for _, v, _ in bars if isinstance(v, list)]
        top = max(values, default=1)
        html = []
        for engine, bars in groups:
            rows = []
            for label, value, css in bars:
                if isinstance(value, list):
                    width = 100 * value[0] / top
                    shown = number(value[0], field)
                    detail = f'median {shown}, range {number(value[1], field)} to {number(value[2], field)}'
                    if css == 'rel':
                        detail = f'{self.release} median {shown}'
                    cell = (f'<span class="track" title="{detail}"><i style="width:{max(width, .8):.2f}%"></i></span>'
                            f'<span class="v">{shown}</span>')
                else:
                    word = {'pending': 'Pending', 'excluded': 'Excluded', 'missing': 'No data'}[value]
                    cell = f'<span class="track"></span><span class="v none">{word}</span>'
                rows.append(f'<div class="row {css}"><span class="m">{label}</span>{cell}</div>')
            note = WEIGHTS[engine]
            warn = ' warn' if engine in ('strata', 'basalt') else ''
            html.append(f'<div class="grp e-{engine}"><div class="gn">{ENGINES[engine]}'
                        f'<small class="w{warn}">{note}</small></div><div class="rows">{"".join(rows)}</div></div>')
        direction = 'higher is better' if higher else 'lower is better'
        return (f'<figure class="chart" id="{gpu}-{key}"><figcaption><h4>{title}</h4>'
                f'<span>{unit} · {direction}</span></figcaption>{"".join(html)}</figure>')

    def table(self, gpu):
        head = ''.join(f'<th scope="col">{spec[1]}</th>' for spec in CHARTS)
        body = []
        for engine in ENGINE_ORDER:
            for mode in (('auto', 'release') if engine == 'localai' else ('mtp', 'off')):
                cells = []
                for key, title, unit, field, n, p, higher in CHARTS:
                    if engine == 'localai':
                        if mode == 'auto':
                            value = self.master(gpu, n, p, field)
                        else:
                            old = self.baseline(gpu, n, p, field)
                            value = old and [old, old, old]
                            if not self.master(gpu, n, p, field):
                                value = None
                        text = '—' if not value else (
                            number(value[0], field) if mode == 'release' else
                            f'{number(value[0], field)} ({number(value[1], field)} to {number(value[2], field)})')
                        if not value and mode == 'auto':
                            text = 'Pending'
                    else:
                        value = self.other(gpu, n, p, engine, mode, field)
                        text = (f'{number(value[0], field)} ({number(value[1], field)} to {number(value[2], field)})'
                                if isinstance(value, list) else {'excluded': 'Excluded', 'missing': '—'}[value])
                    if gpu in CAVEAT and engine == 'localai' and field in DISK_BOUND and (field != 'prefill_tps' or p == 1) \
                            and (field, n, p) != ('ttft_ms', 16384, 1) and text not in ('—', 'Pending'):
                        text += DISK_MARK
                    cells.append(f'<td>{text}</td>')
                if engine == 'basalt' and all(c in ('<td>—</td>',) for c in cells):
                    continue
                label = {'auto': f'Current {self.sha}, auto', 'release': f'{self.release}, auto'}.get(mode) or f'drafting {MODES[mode].lower()}'
                body.append(f'<tr><th scope="row">{ENGINES[engine]} · {label}</th>{"".join(cells)}</tr>')
        return ('<details class="tableview"><summary>Show these numbers as a table, with ranges</summary>'
                '<div class="scroll" tabindex="0" role="region" aria-label="All numbers">'
                f'<table><thead><tr><th scope="col">Engine</th>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
                '<p class="small">Median, then the lowest and highest repeat. A dash means no verified measurement.</p></details>')

    # Panels -----------------------------------------------------------
    def panel(self, gpu):
        name = NAMES[gpu]
        if gpu == 'pro6000':
            status = ('Not compared', 'no engine comparison has run on this card')
            lead = ('We have run kernel experiments on the RTX PRO 6000, but no engine comparison. '
                    'The numbers appear here once the same workloads finish.')
            body = (f'<p class="empty">See the <a href="{self.links["pro6000page"]}">direct packing experiment</a> '
                      'for what ran on this card.</p>')
        elif self.measured(gpu):
            status = ('Current build measured', f'LocalAI {self.sha} against {self.release}')
            new, old = self.master(gpu, 512, 1, 'decode_tps')[0], self.baseline(gpu, 512, 1, 'decode_tps')
            lead = (f'On {escape(name)}, the current LocalAI decodes <strong>{number(new, "decode_tps")} tokens/s</strong> '
                    f'on one stream, {percent(new, old)} against {self.release}.')
            body = self.cards(gpu) + self.charts(gpu)
        else:
            status = ('Current build pending', 'LocalAI is being measured again on this card')
            lead = (f'LocalAI {self.release} and the current build are not measured on {escape(name)} yet. '
                    'The other engines below were measured on 14 December 2026 and stay as a reference. '
                    'LocalAI numbers from earlier builds sit under Reference.')
            body = self.cards(gpu) + self.charts(gpu)
        return (f'<section class="panel" id="panel-{gpu}" data-gpu="{gpu}" aria-labelledby="h-{gpu}">'
                f'<div class="panelhead"><h2 id="h-{gpu}">{escape(name)}</h2>'
                f'<p class="status" title="{status[1]}">{status[0]}</p></div>'
                f'<p class="lead">{lead}</p>{CAVEAT.get(gpu, "")}{body}{EXTRA.get(gpu, "")}</section>')

    def charts(self, gpu):
        charts = ''.join(self.chart(gpu, spec) for spec in CHARTS)
        return ('<h3 class="sub" id="compare-' + gpu + '">Engine by engine</h3>'
                f'<div class="legend" aria-hidden="true">{self.legend()}</div>'
                f'<div class="charts">{charts}</div>{self.table(gpu)}')

    @staticmethod
    def legend():
        names = ''.join(f'<span class="k e-{e}"><i></i>{ENGINES[e]}</span>' for e in ENGINE_ORDER)
        return (names + '<span class="k tex"><i class="solid"></i>Solid: drafting on or automatic</span>'
                '<span class="k tex"><i class="hatch"></i>Hatched: drafting off</span>')

    # Sections ---------------------------------------------------------
    def changes(self):
        rows = []
        for gpu in ORDER:
            if gpu == 'pro6000' or not self.measured(gpu):
                continue
            for title, field, n, p in (('One stream, generating', 'decode_tps', 512, 1),
                                       ('Four streams together', 'throughput_tps', 512, 4),
                                       ('Eight streams together', 'throughput_tps', 512, 8),
                                       ('Reading a 4K prompt', 'prefill_tps', 4096, 1),
                                       ('Reading a 16K prompt', 'prefill_tps', 16384, 1),
                                       ('First token, 512 in (ms)', 'ttft_ms', 512, 1),
                                       ('First token, 16K in (ms)', 'ttft_ms', 16384, 1),
                                       ('One stream, generating after a 16K prompt', 'decode_tps', 16384, 1)):
                new, old = self.master(gpu, n, p, field), self.baseline(gpu, n, p, field)
                if new is None or not old:
                    continue
                better = (new[0] > old) == (field != 'ttft_ms')
                rows.append(f'<tr><th scope="row">{NAMES[gpu]}</th><td>{title}</td><td>{number(old, field)}</td>'
                            f'<td>{number(new[0], field)}</td><td class="{"up" if better else "down"}">{percent(new[0], old)}</td></tr>')
        pending = [NAMES[g] for g in ORDER if g != 'pro6000' and not self.measured(g)]
        thor = next((r for r in self.data['rows'] if r['arm'] == 'master' and r['status'] == 'ok'
                     and r['prompt'] == 512 and r['slots'] == 1 and r.get('cold_ttft_ms')), None)
        old = next((r for r in self.data['checkpoint_rows'] + self.data['rows'] if r['arm'] == 'release'
                    and r.get('cold_ttft_ms') and r['prompt'] == 512 and r['slots'] == 1), None)
        cold = ''
        if thor and old:
            cold = (f'<p>Cold start, including model load: first text after <strong>{thor["cold_ttft_ms"] / 1000:.1f} s</strong>, '
                    f'against {old["cold_ttft_ms"] / 1000:.1f} s on {self.release}. This one got slower. '
                    f'Warm text matched the release in {thor["warm_text_matches"]} of {thor["warm_text_pairs"]} requests, '
                    'because drafting and scheduling changed the sampled path.</p>')
        return ('<section id="changes"><h2>What improved since ' + self.release + '</h2>'
                '<p class="intro2">Latest numbers only. Same weights, same settings, same card. '
                'Lower is better for the first-token rows. Red marks a regression.</p>'
                '<div class="scroll" tabindex="0" role="region" aria-label="Changes since the release">'
                '<table class="changes"><thead><tr><th scope="col">Card</th><th scope="col">Workload</th>'
                f'<th scope="col">{self.release}</th><th scope="col">Current {self.sha}</th><th scope="col">Change</th></tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>'
                f'{cold}'
                f'<p class="small">{" and ".join(pending)}: pending, so they have no row here.</p></section>')


def render(data, latest, links, selected):
    page = Landing(data, latest, links)
    order = [g for g in ORDER]
    def button(gpu):
        pending = '' if page.measured(gpu) or gpu == 'pro6000' else '<span class="dot" title="Current build pending"></span>'
        pressed = 'true' if gpu == selected else 'false'
        return f'<button type="button" value="{gpu}" aria-pressed="{pressed}">{escape(NAMES[gpu])}{pending}</button>'
    buttons = ''.join(button(g) for g in order)
    panels = ''.join(page.panel(g) for g in order)
    return {
        'buttons': buttons, 'panels': panels, 'changes': page.changes(), 'sha': page.sha,
        'pin': data['master_pin'][:8], 'release_sha': data['release_sha'][:8], 'date': data['date'],
    }
