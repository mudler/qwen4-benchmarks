"""Engine adapters: command templates, environment, health check and request body per engine.

Nothing here starts a process. orchestrate.py starts and stops servers with these values.
Templates live in config/commands.json; paths and versions come from the engines config.
"""
import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ANSI = re.compile(r'\x1b\[[0-9;]*m')


class _Fmt(dict):
    def __missing__(self, key):
        raise KeyError(f'template placeholder {{{key}}} has no value')


def fill(value, params):
    if isinstance(value, list):
        return [fill(v, params) for v in value]
    if isinstance(value, dict):
        return {k: fill(v, params) for k, v in value.items()}
    if isinstance(value, str):
        return value.format_map(_Fmt(params))
    return value


def load_commands(path=None):
    return json.loads(Path(path or HERE / 'config/commands.json').read_text())


class Adapter:
    interface = 'http'
    api = 'openai'

    def __init__(self, engine, cfg, commands):
        self.engine, self.cfg = engine, cfg
        self.cmd = commands[engine]
        self.ecfg = cfg['engines'][engine]

    # ---- values -------------------------------------------------------
    def params(self, info, port, app):
        """info: dict(arm, run, ctx, slots, pool). app: scratch directory of this server."""
        arm = self.cmd['arms'].get(info['arm'], {})
        batch = arm.get('batch', self.cmd.get('batch', 2048))
        p = dict(bin=self.ecfg['bin'], model=self.cfg['model']['path'], port=port, slots=info['slots'],
                 pool=info['pool'], ctx=info['ctx'], batch=batch, alias='m', app=str(app),
                 drafter=(self.cfg.get('drafter') or {}).get('path', ''),
                 models_dir=f'{app}/models', modelfile=f'{app}/Modelfile',
                 grpc_server=self.ecfg.get('grpc_server', ''),
                 strata_model=self.ecfg.get('model', ''), ple_gguf=self.ecfg.get('ple_gguf', ''),
                 mtp=self.ecfg.get('mtp', ''), dflash2=self.ecfg.get('dflash2', ''))
        return p

    def prepare(self, p, info):
        """Write per-server files under the scratch directory."""

    def argv(self, p, info):
        raise NotImplementedError

    def env(self, p, info):
        return {}

    health = '/health'

    def post_start(self, p, info):
        """Extra commands (argv lists) to run once the server answers its health check."""
        return []

    def body_fn(self, p, info, cell_family):
        def body(row):
            d = dict(model=p['alias'], prompt=row['prompt'], stream=True, seed=1, temperature=0,
                     max_tokens=row['max_tokens'], ignore_eos=True, cache_prompt=cell_family == 'prefix',
                     stream_options={'include_usage': True})
            return json.dumps(d, ensure_ascii=False).encode()
        return body


class Stock(Adapter):
    def argv(self, p, info):
        arm = self.cmd['arms'].get(info['arm'], {})
        run_args = arm.get('run_args', {}).get(info['run'], self.cmd['run_args'][info['run']])
        return fill(self.cmd['argv'] + run_args, p) + list(self.ecfg.get('extra_args', []))


class LocalAI(Adapter):
    health = '/readyz'

    def prepare(self, p, info):
        app = Path(p['app'])
        models = Path(p['models_dir'])
        models.mkdir(parents=True, exist_ok=True)
        for k in ('model', 'drafter'):
            if p[k]:
                link = models / Path(p[k]).name
                if not link.exists():
                    link.symlink_to(p[k])
                p[k + '_file'] = link.name
        p.setdefault('drafter_file', '')
        arm = self.cmd['arms'][info['arm']]
        p['arm_options'] = '\n'.join('    - ' + o for o in arm.get('options', []) + self.ecfg.get('extra_options', []))
        tpl = (HERE / self.cmd['model_yaml'][info['run']]).read_text()
        (models / f"{p['alias']}.yaml").write_text(tpl.format_map(_Fmt(p)))
        for d in ('data', 'backends', 'gen', 'up', 'config', 'home'):
            (app / d).mkdir(exist_ok=True)

    def argv(self, p, info):
        return fill(self.cmd['argv'], p) + list(self.ecfg.get('extra_args', []))

    def env(self, p, info):
        return {'HOME': f"{p['app']}/home"}


class Ollama(Adapter):
    api = 'ollama'
    health = '/api/version'

    def prepare(self, p, info):
        for d in ('store', 'home'):
            Path(p['app'], d).mkdir(parents=True, exist_ok=True)
        tpl = (HERE / self.cmd['modelfile']).read_text()
        Path(p['modelfile']).write_text(tpl.format_map(_Fmt(p)))

    def argv(self, p, info):
        return fill(self.cmd['argv'], p)

    def env(self, p, info):
        e = fill(self.cmd['env'], p)
        e.update(no_proxy='127.0.0.1', NO_PROXY='127.0.0.1')
        return e

    def post_start(self, p, info):
        return [fill(self.cmd['create_argv'], p)]

    def body_fn(self, p, info, cell_family):
        draft = self.cmd['draft_num_predict'].get(info['run'], 0)
        draft = self.ecfg.get('draft_num_predict', {}).get(info['run'], draft)

        def body(row):
            options = dict(seed=1, temperature=0, num_predict=row['max_tokens'], num_ctx=info['ctx'],
                           num_batch=p['batch'], draft_num_predict=draft)
            d = dict(model=p['alias'], prompt=row['prompt'], stream=True, raw=True, truncate=False,
                     shift=False, keep_alive=-1, options=options)
            return json.dumps(d, ensure_ascii=False).encode()
        return body


class Strata(Adapter):
    interface = 'native'

    def argv(self, p, info):
        a = fill(self.cmd['argv'], p)
        if info['slots'] > 1:
            a += fill(self.cmd['parallel_args'], p)
        return a + fill(self.cmd['run_args'][info['run']], p) + list(self.ecfg.get('extra_args', []))


ADAPTERS = {'stock': Stock, 'localai': LocalAI, 'ollama': Ollama, 'strata': Strata}


def make(engine, cfg, commands=None):
    return ADAPTERS[engine](engine, cfg, commands or load_commands())


# ---- log evidence -----------------------------------------------------------

def spec_evidence(text):
    """Draft counts from a server log: sum of 'N accepted / M generated' lines."""
    text = ANSI.sub('', text)
    acc = gen = 0
    for a, g in re.findall(r'(\d+) accepted\s*/\s*(\d+) generated', text):
        acc += int(a)
        gen += int(g)
    return dict(accepted=acc, generated=gen, rate=(acc / gen if gen else None))


def layout_evidence(text):
    """Effective settings from a llama.cpp style log (also LocalAI backend lines)."""
    text = ANSI.sub('', text)
    inner = ' '.join(re.findall(r'line="([^"]*)"', text)) if 'GRPC stderr' in text else text
    out = {}
    m = re.search(r"n_slots\s*=\s*(\d+),\s*n_ctx_slot\s*=\s*(\d+),\s*kv_unified\s*=\s*'?(\w+)", inner)
    if m:
        out.update(n_slots=int(m[1]), n_ctx_slot=int(m[2]), kv_unified=m[3])
    for k in ('n_ctx', 'n_ctx_seq', 'n_batch', 'n_ubatch'):
        m = re.findall(r'llama_context: ' + k + r'\s*=\s*(\d+)', inner)
        if m:
            out[k] = int(m[-1])
    m = re.search(r'offloaded (\d+)/(\d+) layers', inner)
    if m:
        out['offloaded'] = f'{m[1]}/{m[2]}'
    m = re.search(r'--spec-type (\S+)', inner)
    if m:
        out['spec_type'] = m[1]
    return out
