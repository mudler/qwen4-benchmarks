"""Trace helpers: long prompt generation and trace loading."""
import json
import random
import re
from pathlib import Path

HEADER = 'Document:\n'
SUFFIX = '\n\nSummary:'
SYLLABLES = ['ka', 'vor', 'lin', 'tu', 'mes', 'dra', 'pi', 'son', 'bel', 'rax', 'nu', 'fel', 'gor', 'ish', 'oma', 'tel']
UNIT = re.compile(r'\S+\s*')


def unique_prefix(seed, n=12):
    """Random pseudo-words. Used only to make the first tokens of a request unique (defeats prefix caches)."""
    rnd = random.Random(seed)
    return ' '.join(''.join(rnd.choice(SYLLABLES) for _ in range(rnd.randint(2, 4))) for _ in range(n)) + '\n'


def load_corpus(spec='stdlib'):
    """Natural English text, deterministic for a given spec.

    'stdlib': the docstrings and comment blocks of the Python standard library (sorted by path) after the pydoc topics. The result depends
    on the Python version, so the manifest records its sha256. Any other value is a text file, or a directory of
    text files read in sorted order (use it to pin the corpus across machines)."""
    if spec != 'stdlib':
        p = Path(spec)
        files = sorted(x for x in p.rglob('*') if x.is_file()) if p.is_dir() else [p]
        return '\n\n'.join(x.read_text(errors='replace') for x in files)
    import ast
    import pydoc_data.topics as topics
    import sysconfig
    parts = [topics.topics[k] for k in sorted(topics.topics)]
    root = Path(sysconfig.get_paths()['stdlib'])
    for f in sorted(root.rglob('*.py')):
        rel = f.relative_to(root).parts
        if any(x in ('test', 'tests', 'idlelib', 'site-packages', 'lib2to3', 'turtledemo') or x.startswith('test_') for x in rel):
            continue
        try:
            src = f.read_text(errors='replace')
            tree = ast.parse(src)
        except (SyntaxError, ValueError, OSError):
            continue
        block = []
        for line in src.splitlines() + ['']:        # runs of comment lines are prose too
            if line.lstrip().startswith('#') and not line.lstrip().startswith(('#!', '# -*-')):
                block.append(line.lstrip()[1:].strip())
            else:
                if len(block) >= 3 and sum(map(len, block)) > 120:
                    parts.append(' '.join(block))
                block = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                d = ast.get_docstring(node)
                if d and len(d) > 80:
                    parts.append(d)
    return '\n\n'.join(parts)


def corpus_units(text):
    return UNIT.findall(text)


def extend_units(units, passes=2, every=500):
    """Harness fix 12: the stdlib corpus holds about 500K tokens, too small for a 900K-token prompt. Repeat it in passes;
    a unique marker unit every `every` units (numbered across all passes) keeps every pass distinct from the others."""
    out, n = [], 0
    for p in range(passes):
        for i, u in enumerate(units):
            if i % every == 0:
                n += 1
                out.append(f'\n\n[Document {n}, pass {p + 1}]\n')
            out.append(u)
    return out


def make_long_prompt(tokenizer, target, units, start=0, prefix=''):
    """Raw natural text of exactly `target` tokens for `tokenizer`, taken from `units[start:]`.

    A header, an optional unique prefix, corpus text, single token padding words and a suffix. Deterministic for the
    same corpus, tokenizer, target and start."""
    if target < 64:
        raise ValueError('target too small')
    per_unit = max(0.5, tokenizer.count(''.join(units[start:start + 200])) / 200)

    def text(k, pad=0):
        body = ''.join(units[start:start + k]).rstrip()
        return HEADER + prefix + body + ' the' * pad + SUFFIX

    k = max(1, int(target / per_unit))
    lo = hi = None                       # harness fix 3: bracket k (lo fits, hi is over) and bisect when the estimate oscillates
    for _ in range(60):
        if start + k > len(units):
            raise ValueError('corpus too small for this prompt length (use a larger --corpus)')
        c = tokenizer.count(text(k))
        if c <= target:
            lo = k if lo is None else max(lo, k)
            if target - c < 48:
                break
        else:
            hi = k if hi is None else min(hi, k)
        if lo is not None and hi is not None and hi - lo <= 1:
            k = lo
            break
        per_unit = max(0.5, c / k)
        step = max(1, int(abs(target - c) / per_unit))
        k = k - step if c > target else k + step
        if lo is not None and hi is not None and not lo < k < hi:
            k = (lo + hi) // 2
        k = max(1, k)
    else:
        raise ValueError('could not fit the prompt length')
    pad = target - tokenizer.count(text(k))
    out = text(k, pad)
    if tokenizer.count(out) != target:
        raise ValueError(f'padding did not give exactly {target} tokens')
    return out


def load_rows(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
