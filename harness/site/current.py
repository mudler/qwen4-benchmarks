"""Current LocalAI results and separately measured engine controls."""
from datetime import date
from math import isfinite
from statistics import median

from drafting import DEVICES, ENGINES


def pairs(data):
    """Refuse mixed pins, workloads and incomplete arms in headline comparisons."""
    grouped = {}
    for row in data['rows']:
        key = row['device'], row['model'], row['prompt'], row['slots']
        arm = row['arm']
        pair = grouped.setdefault(key, {})
        if arm not in ('release', 'master') or arm in pair:
            raise ValueError(f'Unexpected release arm in {key}')
        date.fromisoformat(row['date'])
        if (row['localai_sha'] != data[arm + '_sha'] or row['llama_cpp_pin'] != data[arm + '_pin']
                or row['context'] != 32768 or row['output'] != 128
                or row['interface'] != 'POST /v1/completions (streaming)'
                or row['drafting'] != 'automatic (no override)'
                or row['role'] != ('current' if arm == 'master' else 'baseline')):
            raise ValueError(f'Inconsistent revision or settings in {key}')
        pair[arm] = row
    return {key: pair for key, pair in grouped.items()
            if set(pair) == {'release', 'master'}
            and all(row['status'] == 'ok' and row['verified_lengths']
                    and row['launches'] == 2 and row['warm_n'] == 6
                    and row['cached_input_tokens'] is not None
                    and row['evaluated_input_tokens'] + row['cached_input_tokens'] == key[2]
                    for row in pair.values())}


def warm_bursts(launches):
    """Keep the fresh prompt runs separate from the checkpoint replay."""
    grouped = {}
    for run in launches:
        if run['arm'] != 'master' or run['errors'] or run.get('sequence') == 'after_4096':
            continue
        if any(v['cached_input_tokens'] != 0 for v in run['values']):
            continue
        key = run['device'], run['model'], run['prompt'], run['slots']
        grouped.setdefault(key, []).extend(v for v in run['values'] if v['rep'] > 0)
    return grouped


def comparison_rows(data, history, launches):
    # No LocalAI numbers from earlier tests, even when a new cell has no result.
    rows = {}
    for key, item in history.items():
        series, gpu, pack, prompt, slots, engine, mode = key.split('/')
        if engine != 'localai' and series == 'paired':
            rows['/'.join(['current', gpu, pack, prompt, slots, engine, mode])] = item
    by_key = pairs(data)
    warm = warm_bursts(launches)
    for gpu, name in DEVICES.items():
        for model, pack in [('apex', 'APEX'), ('q8', 'Q8_0')]:
            for n, p in ((512, 1), (4096, 1), (16384, 1), (512, 4), (512, 8)):
                pair = by_key.get((name, model, n, p), {})
                row = pair.get('master')
                item = {'valid': bool(row), 'pack': pack, 'revision': data['master_sha'][:8]}
                cached = max((side['cached_input_tokens'] for side in pair.values()), default=0)
                if cached:
                    item.update(valid=False, cached=cached)
                elif row:
                    bursts = warm.get((name, model, n, p), [])
                    if len(bursts) != row['warm_n']:
                        raise ValueError(f'Unexpected burst count for {name} {model} {n} {p}')
                    item['mtp_observed'] = row['mtp_observed']
                    for metric in ('decode_tps', 'prefill_tps', 'aggregate_tps', 'ttft_ms'):
                        v = row[metric]
                        if v is not None and isfinite(v) and v > 0:
                            field = 'throughput_tps' if metric == 'aggregate_tps' else metric
                            samples = [burst[metric] for burst in bursts]
                            if round(median(samples), 4) != v:
                                raise ValueError(f'Inconsistent {field} for {name} {model} {n} {p}')
                            item[field] = [v, round(min(samples), 4), round(max(samples), 4)]
                rows[f'current/{gpu}/{pack}/{n}/{p}/localai/auto'] = item
    return rows


def devices(rows):
    return sorted(DEVICES, key=lambda gpu: not rows[f'current/{gpu}/APEX/512/1/localai/auto']['valid'])


def revision(data):
    sha, pin = data['master_sha'], data['master_pin']
    days = sorted({row['date'] for row in data['rows'] if row['arm'] == 'master'})
    measured = ', '.join(date.fromisoformat(day).strftime('%d %B %Y') for day in days)
    return (f'Measured {measured} · LocalAI API and backend '
            f'[{sha[:8]}](https://github.com/mudler/LocalAI/commit/{sha}) · llama.cpp '
            f'[{pin[:8]}](https://github.com/ggml-org/llama.cpp/commit/{pin})')


def headline(data, order):
    runs = pairs(data)
    table = [f"## LocalAI since {data['release']}", '', revision(data), '',
             f"| GPU | Streams | {data['release']} | {data['master_sha'][:8]} | Change |",
             '|---|---:|---:|---:|---:|']
    pending = []
    by_device = {name: sorted({r['date'] for r in data['rows']
                               if r['device'] == name and r['arm'] == 'master'})
                 for name in DEVICES.values()}
    for gpu in order:
        name = DEVICES[gpu]
        if not any((name, 'apex', 512, p) in runs for p in (1, 4, 8)):
            pending.append(name)
            continue
        for slots in (1, 4, 8):
            pair = runs.get((name, 'apex', 512, slots))
            field = 'decode_tps' if slots == 1 else 'aggregate_tps'
            figures = '— | Pending | —'
            if pair and all(row[field] and not row['cached_input_tokens'] for row in pair.values()):
                old, new = pair['release'][field], pair['master'][field]
                figures = f'{old:,.2f} | {new:,.2f} | **{100 * (new / old - 1):+.1f}%**'
            table.append(f'| {name} | {slots} | {figures} |')
    if len({day for days in by_device.values() for day in days}) > 1:
        table.extend(['', ' · '.join(f"{name} {', '.join(days)}" for name, days in by_device.items() if days)])
    if pending:
        table.extend(['', 'Pending · ' + ', '.join(pending)])
    table.extend(['', 'APEX · 512 input and 128 output tokens per stream. One stream shows warm decode in tokens/s. Four and eight show total tokens/s including prefill.',
                  '', 'Both builds choose drafting and placement automatically. [Cold starts, latency, and settings](reports/release.md)'])
    return '\n'.join(table)


def takeaway(data, order):
    runs = pairs(data)
    for gpu in order:
        name = DEVICES[gpu]
        pair = runs.get((name, 'apex', 512, 1))
        if pair and all(row['decode_tps'] and not row['cached_input_tokens'] for row in pair.values()):
            old, new = pair['release'], pair['master']
            text = (f"On {name}, LocalAI decoded **{new['decode_tps']:,.2f} tokens/s** on one APEX stream, "
                    f"compared with **{old['decode_tps']:,.2f}** on {data['release']}.")
            if old['cold_ttft_ms'] and new['cold_ttft_ms']:
                text += (f"\n\nIncluding model load, the first text arrived after "
                         f"**{new['cold_ttft_ms'] / 1000:.2f} s**, compared with "
                         f"**{old['cold_ttft_ms'] / 1000:.2f} s** on the release.")
            if new['warm_text_pairs']:
                text += (f"\n\nThe two builds returned identical text for "
                         f"**{new['warm_text_matches']} of {new['warm_text_pairs']}** warm requests.")
            return text
    return 'No complete single-stream release comparison yet.'


def summary(rows, device):
    table = ['| Engine | Interface | Weights | Drafting | One stream | Four streams | Eight streams | 4K prefill | 16K prefill |',
             '|---|---|---|---|---:|---:|---:|---:|---:|']
    for engine in ('localai', 'stock', 'ollama', 'polystrata', 'strata', 'basalt'):
        api = {'localai': 'Completions', 'stock': 'Completions', 'ollama': 'Generate'}.get(engine, 'Native')
        for mode in (['auto'] if engine == 'localai' else ['off', 'mtp']):
            cells = [rows.get(f'current/{device}/APEX/512/{p}/{engine}/{mode}') for p in (1, 4, 8)]
            cells += [rows.get(f'current/{device}/APEX/{n}/1/{engine}/{mode}') for n in (4096, 16384)]
            pack = next((cell['pack'] for cell in cells if cell), '—')
            values = []
            fields = ('decode_tps', 'throughput_tps', 'throughput_tps', 'prefill_tps', 'prefill_tps')
            for field, item in zip(fields, cells, strict=True):
                if item and field in item:
                    values.append(f'{item[field][0]:,.2f}')
                elif item and item.get('cached'):
                    values.append('Cached')
                elif engine == 'localai':
                    values.append('Pending')
                else:
                    values.append('Excluded' if item and not item['valid'] else '—')
            label = {'auto': 'Auto', 'off': 'Off', 'mtp': 'MTP'}[mode]
            table.append('| ' + ' | '.join([ENGINES[engine], api, pack, label, *values]) + ' |')
    return '\n'.join(table)


NOTES = ('LocalAI chooses drafting automatically. The other engines ran separately with drafting off or multi-token prediction (MTP) explicitly enabled. '
         'Their results were reported on 14 December 2026. Compare matching weights, interfaces, and memory placement. '
         'Native engines receive token IDs. HTTP servers process text.')

VERSIONS = ('Other builds · llama.cpp d6affb53, Ollama v0.40.21, PolyStrata v0.2.20-poly.14, '
            'Strata v0.2.29, and Basalt v0.7.3. Basalt does not support Thor.')
