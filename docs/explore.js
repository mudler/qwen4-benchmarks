'use strict';

const $ = id => document.getElementById(id);
const buttons = [...document.querySelectorAll('.devices button')];
const filters = ['series', 'weights', 'work', 'metric'];
const params = new URLSearchParams(location.search);
const names = {localai: 'LocalAI', stock: 'llama.cpp', ollama: 'Ollama',
               polystrata: 'PolyStrata', strata: 'Strata', basalt: 'Basalt'};
const groups = [
  ['HTTP · Completions', ['localai', 'stock']],
  ['HTTP · Generate', ['ollama']],
  ['Native · Token IDs', ['polystrata', 'strata', 'basalt']]
];
const methods = {
  decode_tps: 'Decode measures output per stream after the first token.',
  throughput_tps: 'Total throughput includes prefill and counts all output tokens across streams.',
  prefill_tps: 'Prefill measures how fast each stream processes the input prompt.',
  ttft_ms: 'Time to first token measures the wait from the request to the first output token.'
};
const format = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
let device = buttons.find(button => button.value === params.get('gpu')) || buttons[0];
for (const id of filters) {
  if ([...$(id).options].some(opt => opt.value === params.get(id))) $(id).value = params.get(id);
}

function show() {
  const [series, weights, work, metric] = filters.map(id => $(id).value);
  const paired = series === 'paired';
  const drafting = paired && weights === 'APEX' && work.startsWith('512/') && ['decode_tps', 'throughput_tps'].includes(metric);
  $('lead').innerHTML = drafting ? headlines[device.value] : '';
  $('provenance').textContent = paired
    ? 'Reported 14 Dec 2026 · LocalAI v5.2.0 frontend with d946572e backend · llama.cpp d6affb53'
    : device.value === 'rtx5090'
      ? 'Reported 13 Dec 2026 · LocalAI v5.2.0 frontend with 077f2948 backend · llama.cpp 87fc32a'
      : 'Reported 13 Dec 2026 · LocalAI f68b93e7 · llama.cpp e571a692';
  const modes = paired ? ['off', 'mtp'] : ['off'];
  const unit = metric === 'ttft_ms' ? 'ms' : 'tokens/s';
  const prefix = [series, device.value, weights, work].join('/');
  const cell = (engine, mode) => measurements[prefix + '/' + engine + '/' + mode];
  const sample = (engine, mode) => cell(engine, mode)?.[metric];
  const high = Math.max(1, ...Object.keys(names).flatMap(engine =>
    modes.map(mode => sample(engine, mode)?.[2] ?? 0)));
  const scale = v => (100 * v / high).toFixed(3) + '%';
  const rangeRows = [];
  function track(engine, mode) {
    const row = cell(engine, mode);
    const values = sample(engine, mode);
    const state = !row ? (engine === 'strata' && mode === 'mtp' ? 'Unsupported' : 'No run')
                       : !row.valid ? 'Excluded' : 'Unavailable';
    const label = mode === 'mtp' ? 'MTP' : 'Off';
    const measure = values ? format.format(values[0]) : state;
    const spread = values ? format.format(values[1]) + ' – ' + format.format(values[2]) : '—';
    const matches = row?.matches != null ? row.matches + ' / ' + row.requests : '—';
    rangeRows.push('<tr><th scope="row">' + names[engine] + '</th><td>' + label + '</td><td>' +
      measure + '</td><td>' + spread + '</td><td>' + matches + '</td></tr>');
    const bar = values ? '<i style="width:' + scale(values[0]) + '"></i><b style="left:' +
      scale(values[1]) + ';width:' + scale(values[2] - values[1]) + '"></b>' : '';
    return '<div class="track ' + mode + '"><span class="mode">' + label + '</span>' +
      '<div class="line" aria-hidden="true">' + bar + '</div><span class="' +
      (values ? 'number' : 'missing') + '">' + measure + '</span></div>';
  }
  $('plot').innerHTML = groups.map(([title, engines]) => {
    const entries = engines.filter(engine => modes.some(mode => cell(engine, mode)));
    if (!entries.length) return '';
    return '<h3>' + title + '</h3>' + entries.map(engine => {
      const row = cell(engine, 'off') || cell(engine, 'mtp');
      return '<div class="engine"><h4>' + names[engine] + '<small>' + row.pack + '</small></h4>' +
        '<div>' + modes.map(mode => track(engine, mode)).join('') + '</div></div>';
    }).join('');
  }).join('');
  $('ranges').innerHTML = '<thead><tr><th>Engine</th><th>Drafting</th><th>Median (' + unit +
    ')</th><th>Min – max</th><th>Text matches off</th></tr></thead><tbody>' + rangeRows.join('') + '</tbody>';
  $('unit').textContent = unit + (unit === 'ms' ? ' · lower is better' : ' · higher is better');
  $('method').textContent = methods[metric] + ' Bars show medians and whiskers show the full range across measured bursts after warmup. Each stream requests 128 output tokens.';
  $('caveat').textContent = (paired ? 'Multi-token prediction (MTP) can change the output.' : 'This earlier run used no drafting.') +
    ' The 32,768-token context is shared for completions and per slot for Ollama and Basalt. Native engines receive token IDs. Compare only matching interfaces, weights, and placements.' +
    (weights === 'APEX' && device.value === 'rtx5090' && work === '512/1' ? ' PolyStrata prompt times varied after warmup.' : '') +
    (device.value === 'thor' && weights === 'APEX' ? ' This Basalt build lacks support for Thor.' : '') +
    (weights === 'Q8_0' && device.value === 'rtx5090' ? ' CPU expert placement and CPU contention varied on RTX 5090.' : '');
  document.querySelector('.key.mtp').hidden = !paired;
  $('source').href = paired ? 'drafting.html' : 'extended.html';
  $('csv').href = $('csv').dataset[series];
  $('status').textContent = [device.textContent, ...filters.map(id => $(id).selectedOptions[0].textContent), unit].join(', ');
  buttons.forEach(button => button.setAttribute('aria-pressed', button === device));
  $('explorer').hidden = false;
}

function update(id) {
  if (id === 'weights' && $('weights').value === 'NVFP4-GGUF') $('series').value = 'earlier';
  if ($('series').value === 'paired' && $('weights').value === 'NVFP4-GGUF') $('weights').value = 'APEX';
  if (id === 'work' && ['decode_tps', 'throughput_tps'].includes($('metric').value)) {
    $('metric').value = $('work').value.endsWith('/1') ? 'decode_tps' : 'throughput_tps';
  }
  show();
  if (id && location.protocol !== 'file:') {
    const url = new URL(location.href);
    url.searchParams.set('gpu', device.value);
    filters.forEach(key => url.searchParams.set(key, $(key).value));
    url.hash = 'engines';
    history.replaceState(null, '', url);
  }
}
buttons.forEach(button => button.onclick = () => { device = button; update('gpu'); });
filters.forEach(id => $(id).onchange = () => update(id));
update();
