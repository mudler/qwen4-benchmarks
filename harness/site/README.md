# Build the benchmark report

The website works from a local checkout. Open [docs/index.html](../../docs/index.html) in a browser.
The hardware, workload, and metric filters also work offline. Raw measurements and harness links open GitHub.

## Check before publishing

Use Python 3.12 in a virtual environment. Run the commands from the repository root.

```sh
python3 -m pip install --only-binary=:all: --require-hashes -r harness/site/requirements.txt
python3 -B harness/site/check.py
```

The release check reproduces the [release summary](../../data/release/summary.json) and [report](../../reports/release.md) from matched launches.
The check rebuilds the extended and drafting summaries, tables, and charts in a temporary directory.
It compares the output with the repository files, checks the README and site, and runs the report tests.
[GitHub Actions](../../.github/workflows/report.yml) runs the same check on pull requests and pushes to main.

## Refresh the report

Run the following commands at the repository root with Python 3.12 and [Python-Markdown](https://python-markdown.github.io/) 3.11.

```sh
python3 -B harness/release/summary.py data/release --report reports/release.md
python3 -B harness/extended/report.py
python3 -B harness/site/build.py
python3 -B harness/site/check.py
```

The extended generator reads the [serving records](../../data/extended/) and the [drafting records](../../data/draft/http-native/).
It rebuilds both summaries, the extended charts, and the detailed tables.
The site generator reads the summaries and [Markdown reports](../../reports/) to write the README, HTML, and chart data.
The check fails on stale output, missing sections, broken local links, and reports missing from the directory.

The default comparison uses only complete launch pairs from the measured LocalAI revision.
When you update the revision, supply a matching frontend, backend, and llama.cpp pin.
The [release harness](../release/) checks the token counts. Keep checkpoint runs separate.
Missing LocalAI measurements stay pending. The [earlier explorer](../../docs/reference.html) reads a separate dataset.

Edit the [landing template](landing.template), the [landing generator](landing.py), and [generator](build.py) for changes to the report structure.
The landing page shows only the measured LocalAI build, and marks a card with no measurement as pending. The [explorer](explorer.template) keeps every weight format and workload.
Edit [styles](../../docs/style.css) and [filter behavior](../../docs/explore.js) directly.
Add new reports to the appropriate section of `REPORTS`. Keep historical measurements separate when the timing method, settings, or workload changes.
Check the recorded dates and revisions whenever you replace a comparison.

The [publish workflow](../../.github/workflows/pages.yml) checks the site and deploys the [docs directory](../../docs/) with the official Pages actions on every push to main. The site uses relative links, system fonts, and no external requests.
