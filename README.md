# is_even_from_2026 🚀

Why use one modulo operation when you can search a million individual Python `if` statements inside two ZIP files?

## Archive inventory

<!-- stats -->
**456,000 archives** · 456,000,000,000 indexed nonnegative integers

First missing integer: 102,050,000,000 · Missing blocks below maximum: 78

Alternate locations: 546 · Duplicate paths: 0

Last audit: 8 existing archives passed (inventory offset 0).
<!-- /stats -->

This snapshot counts archive paths. The audit covers only the indicated sample.

## Look up a number

```python
from is_even_from_2026 import is_even

print(is_even(-13, fetch=True))  # False
print(is_even(2, fetch=True))    # True
```

The reader uses the absolute value and checks local archives first. Distribution builds omit the ZIP collection. With `fetch=True`, a missing ZIP is requested from GitHub and kept in memory for one lookup. This reveals the million-number range to GitHub. Generated Python is read as text and never executed.

Successful calls return a boolean. Non-integers raise TypeError. Missing local files raise FileNotFoundError. Network failures can raise urllib.error.URLError. Invalid data can raise ValueError or zipfile.BadZipFile.

## Manual commands

Run inventory and generation only in a full checkout. Missing files in a partial copy look like gaps. No command schedules future runs.

| Command | Effect |
| --- | --- |
| `python -m unittest discover -s tests -v` | Run isolated tests with small synthetic archives |
| `python prova.py -13 0 42` | Time local lookups and verify the answers |
| `python maintenance.py --offset 0 --limit 8` | Check every line of eight archives, ordered by starting number |
| `python maintenance.py --refresh` | Audit the sample and update this inventory and locations.json |
| `python generator.py --gaps-only --dry-run` | List missing archive paths below the highest existing block |
| `python generator.py --gaps-only --workers 2` | Fill up to 2,000 gaps without extending coverage |
| `python generator.py --count 1` | Fill the first gap or append one archive |

Install tqdm for generation. The default batch is 2,000 archives. Generation skips nonempty files, including those in alternate folders. Run an audit to check their contents. Only the explicit `--commit` flag stages generated files, commits them and runs `git push`. Review your branch and pending commits first.

## Code map

- `layout.py` maps integer ranges to paths, including historical exceptions.
- `archive.py` reads and validates the nested ZIP format.
- `inventory.py` finds gaps and duplicates on disk.
- `writer.py` generates archives in bounded batches and publishes completed files atomically.

This is a humorous experiment in over-engineering. In everyday Python, use `number % 2 == 0`.
