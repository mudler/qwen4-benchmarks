# Build the benchmark report

The website works from a local checkout. Open [docs/index.html](../../docs/index.html) in a browser.
The hardware, workload, and metric filters also work offline. Raw measurements and harness links open GitHub.

## Refresh the report

Run the following commands at the repository root with Python 3.12 and [Python-Markdown](https://python-markdown.github.io/) 3.11.

```sh
python3 -B -m unittest discover -s harness/extended
python3 -B harness/extended/report.py
python3 -B -m unittest discover -s harness/site
python3 -B harness/site/build.py
python3 -B harness/site/build.py --check
```

The extended generator reads the [serving records](../../data/extended/) and the [drafting records](../../data/draft/http-native/).
It rebuilds both summaries, the extended charts, and the detailed tables.
The site generator reads the summaries and [Markdown reports](../../reports/) to write the README, HTML, and chart data.
The check fails on stale output, missing sections, broken local links, and reports missing from the directory.

Edit the [template](index.template) and [generator](build.py) for changes to the report structure.
Edit [styles](../../docs/style.css) and [filter behavior](../../docs/explore.js) directly.
Add new reports to the appropriate section of `REPORTS`. Keep historical measurements separate when the timing method, settings, or workload changes.
Check the recorded dates and revisions whenever you replace a comparison.

To publish on GitHub Pages, select the [docs directory](../../docs/) on the default branch. The site uses relative links and requires no server-side code.
