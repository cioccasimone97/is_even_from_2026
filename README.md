# is_even_from_2026 🚀

One question. Two ZIP files. Up to a million `if` statements.

`is_even_from_2026` is a Python experiment in taking a perfectly good one-liner and giving it a storage problem. For everyday code, use `number % 2 == 0`. For the scenic route, read on.

**Python 3.8+** · [MIT license](LICENSE) · [Quick start](#quick-start) · [Inventory](#archive-inventory) · [Maintenance](#manual-maintenance) · [Tests](#tests-and-benchmarks)

## Quick start

To try the reader without checking out hundreds of thousands of ZIP files, use a sparse checkout with a recent version of Git.

```bash
git clone --filter=blob:none --no-checkout https://github.com/cioccasimone97/is_even_from_2026.git
cd is_even_from_2026
git sparse-checkout set --no-cone '/*' '!/is_even_from_2026/number_modules/'
git checkout main
```

Run Python from the repository root. The reader uses only the standard library.

```python
from is_even_from_2026 import is_even

print(is_even(-13, fetch=True))  # False
print(is_even(2, fetch=True))    # True
```

**Offline by default.** Call `is_even(42)` when the required ZIP is already present. With `fetch=True`, a missing ZIP is requested from GitHub and held in memory for that call. Repeated lookups can download the same ZIP again. The request reveals the million-number range to GitHub.

Distribution builds exclude the archive collection. For an editable installation from the repository root, run `python -m pip install -e .`. This also installs `tqdm` for generation.

## How a lookup works

Take `is_even(-1_234_567)` in a full checkout.

1. The reader takes the absolute value and selects the block starting at `1_000_000`.
2. It looks for `is_even_from_2026/number_modules/0/1000000.zip`. If the standard path is missing, it checks [locations.json](is_even_from_2026/locations.json) for a historical folder.
3. It opens the inner `1000000.zip` and reads `1000000.py` as text. No generated Python is imported or executed.
4. It scans until it finds `if number == 1234567: return False` and returns `False`.

Each block covers 1,000,000 integers. Each standard folder holds up to 50,000 blocks. Finding the path is cheap. Scanning the lines takes longer for numbers near the end of a block.

### API and errors

```python
is_even(number: int, *, fetch: bool = False) -> bool
```

| Situation | Result |
| --- | --- |
| Matching entry | `True` for even, `False` for odd |
| Non-integer input | `TypeError` |
| Missing local ZIP with fetching disabled | `FileNotFoundError` |
| Remote ZIP unavailable | `urllib.error.HTTPError` for an HTTP error such as 404, or `URLError` for connection failures |
| Invalid ZIP, unexpected member or missing entry | `zipfile.BadZipFile` or `ValueError` |

A missing block leaves the answer unknown. The reader raises an exception instead of returning a parity value.

## Archive inventory

<!-- stats -->
**456,000 archives** · 456,000,000,000 indexed nonnegative integers

First missing integer: 102,050,000,000 · Missing blocks below maximum: 78

Alternate locations: 546 · Duplicate paths: 0

Last audit: 8 existing archives passed (inventory offset 0).
<!-- /stats -->

The inventory counts distinct block starts. Gaps mean the indexed total does not describe a continuous range. The audit checks every line in the indicated sample. These figures change when a maintainer runs `--refresh` and commits the results.

## Manual maintenance

**Use a full checkout for this section.** Generation and inventory scan the files on disk. A partial copy can make existing archives look missing. Both scripts reject Git sparse checkouts. All maintenance is manual.

### Preview and repair gaps

From the repository root, install the generator dependency if needed.

```bash
python -m pip install tqdm
python generator.py --gaps-only --dry-run
```

Review the proposed paths. To fill up to five gaps using two workers, run the following command.

```bash
python generator.py --gaps-only --count 5 --workers 2
```

To fill the earliest gap or extend coverage by one block if there are no gaps, run `python generator.py --count 1`.

| Generator option | Behavior |
| --- | --- |
| `--dry-run` | Print planned paths without writing, committing or pushing |
| `--gaps-only` | Stop at the highest existing block |
| `--count N` | Generate at most N archives. The default of 2,000 can produce two billion entries |
| `--workers N` | Set the worker count. The default is the CPU count capped at eight |
| `--commit` | Stage and commit only the generated paths, then run `git push` |

Review your current branch and unpushed commits before using `--commit`. A push can publish earlier commits too.

The generator writes each archive to a temporary file and publishes it with an atomic rename. It skips nonempty ZIPs, including those in alternate folders. Use an audit to detect corruption.

### Audit and refresh the inventory

```bash
python maintenance.py --offset 0 --limit 8
python maintenance.py --offset 8 --limit 8
```

Offsets are zero-based positions in the sorted list of existing blocks. Each run verifies the header, all expected values in order and the end of each sampled file. The commands above leave tracked files unchanged.

Run `python maintenance.py --refresh` to audit the first eight archives and rewrite the inventory in this README and the alternate-folder map in `locations.json`. Combine it with `--offset` and `--limit` to choose another sample. Review the changes with `git diff` before committing.

## Tests and benchmarks

Run the test suite from the repository root. It uses small temporary ZIPs and mocks network requests.

```bash
python -m unittest discover -s tests -v
```

Compare the beginning, middle and end of the first block with a local archive.

```bash
python prova.py 0 500000 999999
```

For a sparse checkout, use `python prova.py --fetch 0 500000 999999`. Those timings include network transfers. The benchmark checks each result against ordinary Python arithmetic and exits with a nonzero status on failure.

## Project map

| File | Responsibility |
| --- | --- |
| [`__init__.py`](is_even_from_2026/__init__.py) | Public API and optional remote requests |
| [layout.py](is_even_from_2026/layout.py) | Block boundaries and historical paths |
| [archive.py](is_even_from_2026/archive.py) | Nested ZIP reading and full-block validation |
| [inventory.py](is_even_from_2026/inventory.py) | Gap detection and duplicate counting |
| [writer.py](is_even_from_2026/writer.py) | Bounded parallel generation and atomic writes |
| [config_generator.py](is_even_from_2026/config_generator.py) | Archive format constants and default batch size |
| [generator.py](generator.py) · [maintenance.py](maintenance.py) · [prova.py](prova.py) | Manual commands |
| [test_archives.py](tests/test_archives.py) | Regression tests |

Keep the block width and folder size compatible with existing archives. If you only want a smaller run, change `--count`.
