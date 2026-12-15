"""Check relative links and fragments in the Markdown and HTML pages.

Usage: python3 -B tools/check_links.py [PATH ...]

With no arguments the script checks README.md, reports/, docs/ and harness/.
It also maps GitHub links to this repository (blob or tree on main) to local
paths. Other external links are not fetched. Exit code 1 lists every broken target.
"""
import re
import sys
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urldefrag

ROOT = Path(__file__).resolve().parents[1]
REPO_URL = 'https://github.com/mudler/qwen4-benchmarks/'
PATTERNS = ('README.md', 'reports/*.md', 'docs/*.html', 'docs/*.md', 'harness/**/*.md')
ANCHOR = re.compile(r'<a\s+(?:name|id)="([^"]+)"|\sid="([^"]+)"', re.I)
HREF = re.compile(r'(?:href|src)="([^"]+)"', re.I)
MARKDOWN_LINK = re.compile(r'\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
HEADING = re.compile(r'^#{1,6}\s+(.*?)\s*#*\s*$', re.M)


def shown(path):
    try:
        return path.relative_to(ROOT)
    except ValueError:
        return path


def slug(heading):
    """GitHub heading anchor: lower case, punctuation removed, spaces to hyphens."""
    text = re.sub(r'<[^>]+>|[*`]', '', heading).strip().lower()
    return re.sub(r'[^\w\- ]', '', text).replace(' ', '-')


def anchors(path):
    text = path.read_text()
    found = {m.group(1) or m.group(2) for m in ANCHOR.finditer(text)}
    if path.suffix == '.md':
        seen = {}
        for match in HEADING.finditer(text):
            base = slug(match.group(1))
            count = seen.get(base, 0)
            # GitHub adds -1, -2 ... to repeated headings
            found.add(base if count == 0 else f'{base}-{count}')
            seen[base] = count + 1
    return found


def targets(path):
    text = path.read_text()
    links = HREF.findall(text)
    if path.suffix == '.md':
        links += MARKDOWN_LINK.findall(text)
    return [unescape(link) for link in links]


def local_path(link, source):
    """Return the local file for a link, or None when it is external or not checked."""
    if link.startswith(REPO_URL):
        rest = link[len(REPO_URL):]
        match = re.match(r'(?:blob|tree)/main/([^#?]*)', rest)
        if match:
            return ROOT / unquote(match.group(1)).rstrip('/'), urldefrag(link)[1]
        return None
    if link.startswith(('http://', 'https://', 'mailto:', '#')) or not link:
        return None
    url, fragment = urldefrag(link)
    base = source.parent if url else source
    return (base / unquote(url)).resolve(), fragment


def check_file(source, errors):
    for link in targets(source):
        found = local_path(link, source)
        if found is None:
            continue
        target, fragment = found
        if not target.exists():
            errors.append(f'{shown(source)}: missing target {link}')
            continue
        if fragment and target.is_file() and target.suffix in ('.md', '.html'):
            if fragment not in anchors(target):
                errors.append(f'{shown(source)}: missing section {link}')
    # Fragment links to the same page
    for link in re.findall(r'href="#([^"]+)"', source.read_text()):
        if link not in anchors(source):
            errors.append(f'{shown(source)}: missing section #{link}')


def pages(arguments):
    if arguments:
        return [Path(a).resolve() for a in arguments]
    found = set()
    for pattern in PATTERNS:
        found.update(p for p in ROOT.glob(pattern) if p.is_file())
    return sorted(found)


def main(arguments):
    errors = []
    checked = pages(arguments)
    for page in checked:
        check_file(page, errors)
    for error in errors:
        print(error)
    print(f'Checked {len(checked)} pages, {len(errors)} broken links.')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
