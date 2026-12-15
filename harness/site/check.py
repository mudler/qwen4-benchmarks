"""Rebuild the serving reports in isolation, then check the README and Pages."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(*arguments):
    subprocess.run([sys.executable, '-B', *arguments], cwd=ROOT, check=True)


def check_measurements():
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp)
        for folder in ('data/draft', 'data/dflash2-drafting'):
            shutil.copytree(ROOT / folder, target / folder)
        (target / 'reports').mkdir()
        for name in ('drafting.md', 'paged.md'):
            shutil.copyfile(ROOT / 'reports' / name, target / 'reports' / name)
        run('harness/extended/report.py', '--root', temp)
        for path in target.rglob('*'):
            if path.is_file():
                relative = path.relative_to(target)
                source = ROOT / relative
                if not source.is_file() or source.read_bytes() != path.read_bytes():
                    raise SystemExit(f'Stale measurement output: {relative}. Run harness/extended/report.py.')


if __name__ == '__main__':
    check_measurements()
    run('harness/release/summary.py', 'data/release', '--check')
    run('harness/site/build.py', '--check')
    for folder in ('harness/extended', 'harness/extended/native', 'harness/paged', 'harness/release', 'harness/site'):
        run('-m', 'unittest', 'discover', '-s', folder)
