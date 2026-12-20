# is_even_from_2026 🚀

Why use one modulo operation when you can search a million individual Python `if` statements inside two ZIP files?

## Archive inventory

<!-- stats -->
**456,000 archives** · 456,000,000,000 indexed nonnegative integers

First missing integer: 102,050,000,000 · Missing blocks below maximum: 78

Alternate locations: 546 · Duplicate paths: 0

Last audit: 8 existing archives passed (inventory offset 0).
<!-- /stats -->

Counts come from Git paths. Only the sampled archives have their contents checked in each run.

## Usage

```python
from is_even_from_2026 import is_even

print(is_even(-13, fetch=True))  # False
print(is_even(2, fetch=True))    # True
```

Local archives take precedence. Distribution builds omit the archive collection to save space. Without a local archive, use `fetch=True` to request just the matching ZIP from main. This reveals the million-number range to GitHub. No archive is saved. The reader matches literal return lines and never runs downloaded code.

Version 2026.2.0 returns booleans for successful lookups. Catch TypeError for non-integers, FileNotFoundError for missing local files, urllib.error.URLError for network errors, and ValueError or zipfile.BadZipFile for malformed entries or ZIPs. Negative inputs share archives with their absolute values.

## Maintenance

[Archive maintenance](https://github.com/cioccasimone97/is_even_from_2026/actions/workflows/maintenance.yml) runs Mondays at 04:17 UTC. It verifies up to eight existing archives per run, checks every line against its expected value, and benchmarks three positions in the first archive. Use the manual offset input for a specific batch (zero-based position in the sorted inventory). A manual run skips generation.

Scheduled runs add one million-number archive until the inventory reaches 500,000 archives. They fill gaps first. Failed audits stop publication. Disable the workflow to pause scheduled changes.

For a **full checkout** only, install tqdm and run `python generator.py` for 2,000 archives. Add `--commit` to commit and push. The local generator scans disk and cannot see files omitted by sparse checkout.

Run `python -m unittest discover -s tests -v` for isolated tests or `python prova.py` for local timing examples.

This is a humorous experiment in over-engineering. In everyday Python, use `number % 2 == 0`.
