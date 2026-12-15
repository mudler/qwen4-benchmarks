"""Publish the Qwen4 report to GitHub Markdown and a static Pages directory."""
import argparse
import csv
from collections import defaultdict
from html import escape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urldefrag

import markdown

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness/extended'))
from drafting import DEVICES, ENGINES, LABELS
from overview import NV, baseline, families
import current
import landing
import paged

REPO = 'https://github.com/mudler/qwen4-benchmarks'
DRAFT = 'data/draft/http-native/summary.csv'
BASE = 'data/extended/summary.csv'
REPORTS = {
    'Serving and drafting': {
        'drafting': 'Drafting by GPU and engine',
        'extended': 'Prompt lengths and concurrent requests',
        'paged': 'Paged serving under 35 workloads',
        'quantization': 'Weights and embedding formats',
        'basalt': 'Basalt and LocalAI on long prompts',
        'dflash2-drafting': 'DFlash2 on GB10',
    },
    'Long context on GB10': {
        '128k': '128K workload', '256k': '256K workload',
        '512k': '512K workload', '1m': '1M workload',
        'history': 'Smoke tests and build hashes',
        'settings': 'Server settings', 'method': 'Test method', 'known-issues': 'Known issues',
    },
    'Advanced experiments': {
        'pro6000': 'Direct packing on RTX PRO 6000',
        'q5-down': 'Q5_K down projection on RTX 5090',
        'cuda-dec14': 'CUDA kernels and launch counts',
        'experts': 'Routed experts',
        'gb10-direct': 'Direct packing on GB10',
        'gb10-holdout': 'GB10 routing checks',
        'rtx5090-direct': 'Direct packing on RTX 5090',
    },
}
CAPTIONS = [
    'The drafting replay and the earlier serving tests use separate runs. Each requests 128 output tokens per stream.',
    'These historical tests ran once per setting. The engines used different context limits and slot counts. Use completed request counts when engines did unequal work.',
    'These tests examine changes to specific backend operations. The results apply to the listed builds and hardware.',
]


def read_csv(path):
    with (ROOT / path).open() as source:
        return list(csv.DictReader(source))


def measurements():
    """Follow the exact placement and pack choices of the extended report."""
    groups = defaultdict(list)
    for row in read_csv(BASE):
        groups[tuple(row[k] for k in ('device', 'weights', 'mode', 'interface'))].append(row)
    control = []
    for device in DEVICES:
        for weights in families(groups):
            for engine, key, cells in baseline(groups, device, weights):
                if weights == NV and engine == 'basalt':
                    continue  # This is the same native pack already included under APEX.
                control.extend(cells.values())
    result = {}
    for series, rows in [('paired', read_csv(DRAFT)), ('earlier', control)]:
        for row in rows:
            device, engine = row['device'], row['engine']
            weight = 'Q8_0' if row['weights'] == 'Q8_0' else NV if row['weights'] == NV else 'APEX'
            key = '/'.join([series, device, weight, row['prompt_tokens'], row['concurrency'],
                            engine, 'mtp' if row['mode'] == 'mtp' else 'off'])
            if key in result:
                raise ValueError(f'Duplicate measurement {key}')
            valid = (row['valid_reps'] == row['reps'] and int(row['reps']) >= 3
                     and row['completed'] == row['expected'])
            item = {'valid': valid, 'pack': LABELS.get(row['weights'], row['weights']),
                    'requests': int(row['expected'])}
            if valid:
                for metric in ('decode_tps', 'prefill_tps', 'throughput_tps', 'ttft_ms'):
                    if row[metric]:
                        item[metric] = [float(row[metric + suffix]) for suffix in ('', '_min', '_max')]
                if row.get('matches_off'):
                    item['matches'] = int(row['matches_off'])
            result[key] = item
    return result


def value(item, metric):
    if not item:
        return '—'
    if not item['valid']:
        return 'excluded'
    return f'{item[metric][0]:,.2f}' if metric in item else 'n/a'


def summary(rows):
    lines = ['| Engine | Interface | Weights | One, off | One, MTP | Eight, off | Eight, MTP |',
             '|---|---|---|---:|---:|---:|---:|']
    for engine in ('localai', 'stock', 'ollama', 'polystrata', 'strata', 'basalt'):
        api = {'localai': 'Completions', 'stock': 'Completions', 'ollama': 'Generate'}.get(engine, 'Native')
        cells = [rows.get(f'paired/rtx5090/APEX/512/{p}/{engine}/{mode}')
                 for p in (1, 8) for mode in ('off', 'mtp')]
        numbers = [value(cell, 'decode_tps' if i < 2 else 'throughput_tps')
                   for i, cell in enumerate(cells)]
        lines.append('| ' + ' | '.join([ENGINES[engine], api, cells[0]['pack'], *numbers]) + ' |')
    return '\n'.join(lines)


def highlights(rows, device="rtx5090"):
    def rate(p, mode):
        return value(rows[f'paired/{device}/APEX/512/{p}/localai/{mode}'],
                     'decode_tps' if p == 1 else 'throughput_tps')
    return (f'On {DEVICES[device]} with APEX and 512 input tokens, LocalAI decoded **{rate(1, "mtp")} tokens/s** with multi-token prediction (MTP) '
            f'and **{rate(1, "off")}** with drafting off. At eight streams, total throughput was '
            f'**{rate(8, "mtp")} tokens/s** with MTP and **{rate(8, "off")}** with drafting off.')


def slug(title, separator='-'):
    return re.sub(r'[^\w -]', '', title.lower()).replace(' ', separator)


def legacy_links():
    """Keep earlier GitHub README fragments pointing to the moved sections."""
    seen = defaultdict(int)
    for report in ('extended', 'history'):
        text = (ROOT / f'reports/{report}.md').read_text()
        if report == 'extended':
            text = text.split('## CUDA patch decisions')[0]
        titles = re.findall(r'^#+ (.+)$', text, re.M)
        if report == 'extended':
            titles = titles[1:]
        for title in titles:
            key = slug(title)
            anchor = key + (f'-{seen[key]}' if seen[key] else '')
            seen[key] += 1
            yield f'<a name="{anchor}"></a>[{title}](reports/{report}.md#{anchor})'
    yield '<a name="rtx5090-q8-0-experts-ram-completions"></a>[RTX 5090 placement](reports/extended.md#rtx5090-q8-0-experts-ram-completions)'


def directory():
    for (group, reports), note in zip(REPORTS.items(), CAPTIONS):
        yield f'### {group}\n\n{note}\n'
        yield ' · '.join(f'[{title}](reports/{key}.md)' for key, title in reports.items()) + '\n'


def readme(rows, lead, order, takeaway):
    tables = []
    for gpu in order:
        title = DEVICES[gpu]
        table = current.summary(rows, gpu)
        if not any(rows[f'current/{gpu}/APEX/512/{p}/localai/auto']['valid'] for p in (1, 4, 8)):
            tables.append(f'**{title}** · Current LocalAI results pending.')
        elif tables:
            tables.append(f'<details><summary>{title}</summary>\n\n{table}\n\n</details>')
        else:
            tables.append(f'### {title}\n\n{table}')
    return f"""# How fast do inference engines serve Qwen4?

Serving speed and capacity of Qwen4-35B-A3B on several inference engines, LocalAI among them, measured on NVIDIA GB10, Thor and RTX 5090. The full report is [reports/release.md](reports/release.md). The website is in [docs/](docs/).

**Contents:** every folder and file, with its status, is listed in [docs/CONTENTS.md](docs/CONTENTS.md).

{takeaway}

{lead}

## Engine comparison

{current.NOTES}

{current.VERSIONS}

The stream columns use 512 input and 128 output tokens per request. All rates show warm medians in tokens/s.
Prefill divides 4,096 or 16,384 input tokens by the engine’s reported prompt time for one stream.
Engine timers can cover different work. Time to first text uses the client clock.
One stream measures decode after the first token. Four and eight streams measure total output including prefill.
The other engines reported no cached tokens in their long-prompt runs.
A dash means no verified measurement. Pending means the current LocalAI comparison lacks two complete launch pairs.
Cached prompts reuse earlier work. See the [release measurements](reports/release.md) for evaluated token counts.

{(chr(10)*2).join(tables)}

[Release measurements](data/release/) · [Reproduce the comparison](harness/release/) · [Build the interactive report](harness/site/)

<a name="report-guide"></a>

## Reference

Earlier LocalAI builds, engine controls, and individual experiments use separate settings.

{chr(10).join(directory())}
[Request records](data/) · [Charts](charts/) · [Reproduce a run](harness/)

<details>
<summary>Previous README sections</summary>

{(chr(10)*2).join(legacy_links())}

</details>
"""


HOME_TITLE = 'How fast do inference engines serve Qwen4?'
DESCRIPTION = ('Speed of several inference engines on Qwen4-35B-A3B: prompt reading, generating, parallel streams '
               'and first-token time. LocalAI is one of the engines compared.')


def page(title, contents, home=False):
    heading = HOME_TITLE if home else escape(title) + ' · Qwen4 benchmarks'
    summary = DESCRIPTION if home else f'{escape(title)}. Qwen4-35B-A3B serving benchmarks of several inference engines, LocalAI among them.'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{heading}</title>
<meta name="description" content="{summary}">
<meta property="og:type" content="website">
<meta property="og:title" content="{heading}">
<meta property="og:description" content="{summary}">
<link rel="icon" href="mark.svg">
<link rel="stylesheet" href="style.css">
<script src="theme.js"></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header><nav aria-label="Main"><a class="brand" href="index.html"><img src="mark.svg" width="38" height="32" alt="">Qwen4 benchmarks</a>
<a href="index.html#results">Results</a><a href="paged-serving.html">Paged serving</a><a href="index.html#changes">Changes</a><a href="index.html#method">Method</a><a href="index.html#reference">Reference</a>
<a href="{REPO}">GitHub ↗</a><button type="button" class="theme" id="theme" hidden aria-label="Switch between light and dark theme">Theme</button></nav></header>
<main id="main">
{contents}
</main>
<footer><a href="index.html">Qwen4-35B-A3B</a><a href="index.html#weights">What do APEX and NVFP4 mean?</a><a href="{REPO}/tree/main/harness">Reproduce a run ↗</a><a href="#main">Back to top ↑</a></footer>
<script src="site.js"></script>
</body>
</html>
"""


def repository_url(path):
    base, _ = urldefrag(path)
    target = ROOT / base
    if not target.exists():
        raise ValueError(f'Broken path {base}')
    kind = 'tree' if target.is_dir() else 'blob'
    return f'{REPO}/{kind}/main/{path}'


def render(md):
    return markdown.markdown(md, extensions=['tables', 'fenced_code', 'sane_lists', 'toc'],
                             extension_configs={'toc': {'slugify': slug, 'permalink': False}})


def article(name, title):
    def rewrite(match):
        attr, href = match.groups()
        if href.startswith(('https://', 'http://', '#')):
            return match.group()
        path, fragment = urldefrag(href)
        target = (ROOT / 'reports' / path).resolve().relative_to(ROOT)
        if target == Path('README.md') and not fragment:
            url = 'index.html'
        elif target.parent == Path('reports') and target.suffix == '.md':
            url = target.with_suffix('.html').name + ('#' + fragment if fragment else '')
        elif attr == 'src' and target.parent == Path('charts'):
            url = 'charts/' + target.name
        else:
            url = repository_url(str(target) + ('#' + fragment if fragment else ''))
        return f'{attr}="{url}"'

    html = render((ROOT / f'reports/{name}.md').read_text())
    html = re.sub(r'(href|src)="([^"]+)"', rewrite, html)
    html = html.replace('<table>', '<div class="scroll" tabindex="0" role="region" aria-label="Scrollable table"><table>')
    html = html.replace('</table>', '</table></div>')
    headings = re.findall(r'<h2 id="([^"]+)">(.+?)</h2>', html)
    links = ''.join(f'<a href="#{key}">{text}</a>' for key, text in headings)
    toc = f'<details class="contents"><summary>On this page</summary>{links}</details>' if links else ''
    links = '<a href="index.html">← Current LocalAI results</a>'
    if name != 'release':
        links = '<a href="reference.html#reports">Reference</a>' + links
    banner = ''
    if name in ('128k', '256k', '512k', '1m'):
        banner = ('<p class="banner" role="note"><strong>Reference, earlier builds.</strong> The 200K and 400K first-token cells in this report '
                  'are under re-measurement: the LocalAI lead at one repeat was not reproduced on current master. '
                  'Contexts that not every engine finished are not a ranking.</p>')
    return page(title, f"""<div class="crumb">{links}
<a href="{REPO}/blob/main/reports/{name}.md">Markdown source ↗</a></div>
{toc}{banner}
<article>{html}</article>""")


def reference(rows, lead):
    contents = (ROOT / 'harness/site/reference.template').read_text()
    contents = contents.replace('@release', render(lead))
    contents = contents.replace('Model report · December 2026', 'Reference · Earlier builds')
    contents = contents.replace('Engine comparison', 'Earlier engine comparisons')
    contents = contents.replace('LocalAI serving speed on RTX 5090, GB10, and Thor.', '<a href="index.html">Return to current results →</a>')
    contents = contents.replace('@highlights', render(highlights(rows)))
    contents = contents.replace('@summary', render(summary(rows)))
    contents = contents.replace('@draft', repository_url(DRAFT)).replace('@base', repository_url(BASE))
    directory_html = []
    for (group, reports), note in zip(REPORTS.items(), CAPTIONS):
        links = ''.join(f'<a href="{name}.html">{title} <span>→</span></a>\n' for name, title in reports.items())
        directory_html.append(f'<section class="chapter"><div><h3>{group}</h3><p>{note}</p></div><div>{links}</div></section>')
    return page('Reference', contents.replace('@reports', '\n'.join(directory_html)))


def hardware_summary(rows):
    table = ['## LocalAI with multi-token prediction', '',
             'APEX · 512 input and 128 output tokens per stream.', '',
             '| Device | One stream | Four streams | Eight streams |',
             '|---|---:|---:|---:|']
    for device, name in DEVICES.items():
        numbers = [value(rows.get(f'paired/{device}/APEX/512/{p}/localai/mtp'),
                         'decode_tps' if p == 1 else 'throughput_tps') for p in (1, 4, 8)]
        table.append('| ' + ' | '.join([name, *numbers]) + ' |')
    table.extend(['', 'Warm tokens/s. One stream shows decode after the first token. Four and eight streams show total throughput including prefill.',
                  '', 'Reported 14 December 2026 · LocalAI v5.2.0 frontend with backend d946572e.'])
    return '\n'.join(table)


def explorer(rows, lead, order, takeaway):
    contents = (ROOT / 'harness/site/explorer.template').read_text()
    contents = contents.replace('@release', render(lead).replace('reports/release.md', 'release.html'))
    contents = contents.replace('@takeaway', render(takeaway))
    contents = contents.replace('@highlights', current.NOTES)
    contents = contents.replace('@versions', current.VERSIONS)
    contents = contents.replace('@summary', render(current.summary(rows, order[0])))
    contents = contents.replace('@device', DEVICES[order[0]])
    contents = contents.replace('@draft', repository_url(DRAFT))
    contents = contents.replace('@source', repository_url('data/release/summary.json'))
    contents = contents.replace(f'value="{order[0]}" aria-pressed="false"', f'value="{order[0]}" aria-pressed="true"')
    return page('Explorer', contents)


def index(rows, data, order):
    links = {
        'commit': f"https://github.com/mudler/LocalAI/commit/{data['master_sha']}",
        'release': repository_url('data/release/summary.json'),
        'history': 'history.html',
        'long': repository_url('data/summary-cells.csv'),
        'pro6000': repository_url('data/pro6000/'),
        'pro6000page': 'pro6000.html',
        **{gpu: repository_url(f'data/draft/http-native/{gpu}/') for gpu in DEVICES},
    }
    parts = landing.render(data, rows, links, order[0])
    contents = (ROOT / 'harness/site/landing.template').read_text()
    contents = contents.replace('@buttons', parts['buttons']).replace('@panels', parts['panels'])
    contents = contents.replace('@changes', paged.teaser() + parts['changes']).replace('@release', data['release'])
    contents = contents.replace('@harness', repository_url('harness/'))
    reports = []
    for (group, items), note in zip(REPORTS.items(), CAPTIONS):
        links_html = ''.join(f'<a href="{name}.html">{title} <span>→</span></a>\n' for name, title in items.items())
        reports.append(f'<section class="chapter"><div><h3>{group}</h3><p>{note}</p></div><div>{links_html}</div></section>')
    reports.append('<section class="chapter"><div><h3>Explorers</h3><p>Filter every weight format and workload, or open the earlier comparison with its older pins.</p></div><div>'
                   '<a href="explorer.html">All weights and workloads <span>→</span></a>'
                   '<a href="reference.html">Earlier engine comparison <span>→</span></a>'
                   '<a href="release.html">Release measurements <span>→</span></a></div></section>')
    contents = contents.replace('@reports', '\n'.join(reports))
    footer = (f'<section class="prose pins" id="pins"><h2>Builds and date</h2><p>Release comparison measured {data["date"]} · '
              f'LocalAI <a href="https://github.com/mudler/LocalAI/commit/{data["master_sha"]}">{parts["sha"]}</a> '
              f'against {data["release"]} ({parts["release_sha"]}) · llama.cpp '
              f'<a href="https://github.com/ggml-org/llama.cpp/commit/{data["master_pin"]}">{parts["pin"]}</a>.</p>'
              f'<p>{current.VERSIONS} Raw data and scripts live in the <a href="{REPO}">repository</a>.</p></section>')
    contents += footer
    return page(HOME_TITLE, contents, home=True)


def paged_page():
    parts = paged.render()
    contents = (ROOT / 'harness/site/paged.template').read_text()
    for key in ('buttons', 'panels', 'read', 'earlier'):
        contents = contents.replace('@' + key, parts[key])
    contents = contents.replace('@harness', repository_url('harness/paged/'))
    return page('Paged serving', contents)


def build():
    rows = measurements()
    data = json.loads((ROOT / 'data/release/summary.json').read_text())
    launches = json.loads((ROOT / 'data/release/measurements.json').read_text())['launches']
    latest = current.comparison_rows(data, rows, launches)
    order = current.devices(latest)
    lead = current.headline(data, order)
    takeaway = current.takeaway(data, order)
    yield 'README.md', readme(latest, lead, order, takeaway)
    yield 'docs/index.html', index(latest, data, order)
    yield 'docs/explorer.html', explorer(latest, lead, order, takeaway)
    yield 'docs/paged-serving.html', paged_page()
    yield 'docs/release.html', article('release', 'LocalAI release comparison')
    yield 'docs/reference.html', reference(rows, hardware_summary(rows))
    records = ',\n'.join(f'{json.dumps(key)}: {json.dumps(item, allow_nan=False)}' for key, item in sorted(latest.items()))
    yield 'docs/current.js', f'const measurements = {{\n{records}\n}};\n'
    records = ',\n'.join(f'{json.dumps(key)}: {json.dumps(item, allow_nan=False)}' for key, item in sorted(rows.items()))
    headlines = {device: render(highlights(rows, device)) for device in DEVICES}
    provenance = {
        'paired': 'Reported 14 Dec 2026 · LocalAI v5.2.0 frontend with d946572e backend · llama.cpp d6affb53',
        'rtx5090': 'Reported 13 Dec 2026 · LocalAI v5.2.0 frontend with 077f2948 backend · llama.cpp 87fc32a',
        'gb10': 'Reported 13 Dec 2026 · LocalAI f68b93e7 · llama.cpp e571a692',
        'thor': 'Reported 13 Dec 2026 · LocalAI f68b93e7 · llama.cpp e571a692',
    }
    yield 'docs/data.js', f'const provenance = {json.dumps(provenance)};\nconst headlines = {json.dumps(headlines)};\nconst measurements = {{\n{records}\n}};\n'
    for chapter in REPORTS.values():
        for name, title in chapter.items():
            yield f'docs/{name}.html', article(name, title)
    for chart in sorted((ROOT / 'charts').glob('*.svg')):
        yield f'docs/charts/{chart.name}', chart.read_text()


def check_links(outputs):
    """Check all internal page, asset, and fragment targets before publishing."""
    for path, text in outputs.items():
        if not path.endswith('.html'):
            continue
        for href in re.findall(r'(?:href|src)="([^"]+)"', text):
            if href.startswith(('https://', 'http://')):
                continue
            url, anchor = urldefrag(href)
            dest = f'docs/{url}' if url else path
            if dest not in outputs and not (ROOT / dest).is_file():
                raise ValueError(f'Unknown target {href} in {path}')
            if anchor and not any(f'{attr}="{anchor}"' in outputs[dest] for attr in ('id', 'name')):
                raise ValueError(f'Unknown section {href} in {path}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='fail if generated files differ')
    args = parser.parse_args()
    outputs = dict(build())
    reports = {ROOT / f'reports/{name}.md' for group in REPORTS.values() for name in group}
    reports.add(ROOT / 'reports/release.md')
    if set((ROOT / 'reports').glob('*.md')) != reports:
        raise ValueError('Add all reports to the directory')
    check_links(outputs)
    for path, text in outputs.items():
        target = ROOT / path
        if args.check:
            if not target.exists() or target.read_text() != text:
                raise SystemExit(f'Stale report: {path}')
        else:
            target.parent.mkdir(exist_ok=True)
            target.write_text(text)


if __name__ == '__main__':
    main()
