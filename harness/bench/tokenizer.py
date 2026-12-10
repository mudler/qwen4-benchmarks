"""Token counting and encoding backends.

A backend has `encode(text) -> list[int]` and `count(text) -> int`.
Select one with a spec string:

  pack:DIR     DIR holds a module `tokenizer_pack` (or any module named by
               the env var BENCH_PACK_MODULE) with `load_tokenizer()`. The
               tokenizer needs `encode(text, parse_special=False)`.
  server:URL   a llama.cpp style server with POST /tokenize.
  words        mock backend for tests: one token per whitespace word.
"""
import hashlib
import http.client
import importlib
import json
import os
import re
import sys
import urllib.parse


class WordsTokenizer:
    """One token per whitespace separated word. Only for tests."""
    name = 'words'

    def encode(self, text):
        return [int(hashlib.md5(w.encode()).hexdigest()[:6], 16) for w in text.split()]

    def count(self, text):
        return len(text.split())


class PackTokenizer:
    name = 'pack'

    def __init__(self, directory):
        sys.path.insert(0, str(directory))
        mod = importlib.import_module(os.environ.get('BENCH_PACK_MODULE', 'tokenizer_pack'))
        self.tk = mod.load_tokenizer()

    def encode(self, text):
        return list(self.tk.encode(text, parse_special=False))

    def count(self, text):
        return len(self.encode(text))


class HfTokenizer:
    """tokenizer.json of the model, read with the `tokenizers` package (a pack tokenizer can be tied to one model)."""
    name = 'hf'

    def __init__(self, path):
        from tokenizers import Tokenizer
        self.tk = Tokenizer.from_file(str(path))

    def encode(self, text):
        return self.tk.encode(text, add_special_tokens=False).ids

    def count(self, text):
        return len(self.encode(text))


class ServerTokenizer:
    name = 'server'

    def __init__(self, url):
        u = urllib.parse.urlparse(url)
        self.host, self.port = u.hostname, u.port or 80

    def encode(self, text):
        c = http.client.HTTPConnection(self.host, self.port, timeout=300)
        try:
            c.request('POST', '/tokenize', json.dumps({'content': text, 'add_special': False}),
                      {'Content-Type': 'application/json'})
            r = c.getresponse()
            data = r.read()
            if r.status != 200:
                raise RuntimeError(f'/tokenize status {r.status}')
            return json.loads(data)['tokens']
        finally:
            c.close()

    def count(self, text):
        return len(self.encode(text))


def load(spec):
    if spec == 'words':
        return WordsTokenizer()
    kind, _, arg = spec.partition(':')
    if kind == 'pack' and arg:
        return PackTokenizer(arg)
    if kind == 'hf' and arg:
        return HfTokenizer(arg)
    if kind == 'server' and arg:
        return ServerTokenizer(arg)
    raise ValueError(f'bad tokenizer spec: {spec!r} (use pack:DIR, server:URL or words)')
