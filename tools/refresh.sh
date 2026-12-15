#!/bin/sh
# Rebuild the reports, charts and site from the data, run the checks, and print the commit commands.
# Run it from anywhere inside the repository. It changes no git state.
set -eu
cd "$(dirname "$0")/.."

python3 -B harness/release/summary.py data/release --report reports/release.md
python3 -B harness/extended/report.py
python3 -B harness/build_report.py --data data --root . --status-file harness/report-status.json
# build_report.py also writes helper files that no page uses
rm -f data/build.json data/status_table.md data/summary_128k.md data/summary_256k.md data/summary_512k.md data/summary_1m.md
python3 -B harness/charts.py --data data --out charts
python3 -B harness/site/build.py
python3 -B harness/site/check.py
python3 -B -m unittest discover -s harness/tests
python3 -B tools/check_links.py

echo
echo "All checks passed. To publish, review the diff, then run:"
echo "  git add -A"
echo "  git commit        # subject up to 50 characters, imperative"
echo "  git push origin HEAD:main"
