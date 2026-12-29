# is_even_from_2026 🚀

One question. Two ZIP files. Up to a million `if` statements.

`is_even_from_2026` is a Python experiment in taking a perfectly good one-liner and giving it a storage problem. For everyday code, use `number % 2 == 0`. For the scenic route, read on.

**Python 3.8+** · [MIT license](LICENSE) · [Quick start](#quick-start) · [Inventory](#archive-inventory) · [Maintenance](#manual-maintenance) · [V3 migration](#manual-v3-migration) · [Tests](#tests-and-benchmarks)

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

**Offline by default.** Call `is_even(42)` when the required ZIP is already present. With `fetch=True`, a missing ZIP is requested from GitHub and cached in memory. Transient errors get up to three attempts. The request reveals the million-number range to GitHub.

Distribution builds exclude the archive collection. For an editable installation from the repository root, run `python -m pip install -e .`. Use `python -m pip install -e ".[progress]"` for an optional progress bar.

## Batch queries and caching

```python
from is_even_from_2026 import is_even_many, configure_cache, cache_info, clear_cache

configure_cache(16 * 1024 * 1024)
print(is_even_many([2, -13, 2], fetch=True))  # [True, False, True]
print(cache_info())
clear_cache()
```

Batch queries group numbers by archive and preserve order. The shared LRU defaults to 32 MiB of payloads and 4,096 entries. Python metadata and temporary decompression buffers are extra. Use `configure_cache(0)` to disable caching. Local keys include file metadata. Remote keys rotate every five minutes. Call `clear_cache()` to force a fresh lookup.

## How a lookup works

Take `is_even(-1_234_567)` in a full checkout.

1. The reader takes the absolute value and selects the block starting at `1_000_000`.
2. It looks for `is_even_from_2026/number_modules/0/1000000.zip`. If the standard path is missing, it checks [locations.json](is_even_from_2026/locations.json) for a historical folder.
3. It opens the inner `1000000.zip`. For V3 it reads `1230000.py` as text. Older single-module archives use `1000000.py`. No generated Python is imported or executed.
4. It scans until it finds `if number == 1234567: return False` and returns `False`.

Each block covers 1,000,000 integers. Each standard folder holds up to 50,000 blocks. V3 limits the scan to 10,000 entries per lookup.

### API and errors

```python
is_even(number: int, *, fetch: bool = False) -> bool
```

| Situation | Result |
| --- | --- |
| Matching entry | `True` for even, `False` for odd |
| Non-integer or boolean input | `TypeError` |
| Missing local ZIP with fetching disabled | `FileNotFoundError` |
| Remote ZIP unavailable | `urllib.error.HTTPError` for an HTTP error such as 404, or `URLError` for connection failures |
| Invalid ZIP, unexpected member or missing entry | `zipfile.BadZipFile` or `ValueError` |

A missing block leaves the answer unknown. The reader raises an exception instead of returning a parity value.

## Archive inventory

<!-- stats -->
**536,078 archives** · 536,078,000,000 indexed nonnegative integers

First missing integer: 536,078,000,000 · Missing blocks below maximum: 0

Alternate locations: 546 · Duplicate paths: 0

Last audit: 8 existing archives passed (inventory offset 0).
<!-- /stats -->

The inventory counts distinct block starts. Gaps mean the indexed total does not describe a continuous range. The audit checks every line in the indicated sample. These figures change when a maintainer runs `--refresh` and commits the results.

## Manual maintenance

**Use a full checkout for this section.** Generation and inventory scan the files on disk. A partial copy can make existing archives look missing. All maintenance is manual.

### V3 archive format

Generation and repair always write V3. Run `python generator.py --count 1`
for one new block. V3 uses LZMA on the outer ZIP and DEFLATE on inner
modules of up to 10,000 entries. Python needs LZMA support. Existing
archives remain readable until you choose to migrate them.

### Preview and repair gaps

Optionally install the progress bar.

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
| `--workers N` | Set the worker count. The default caps workers at eight and may reduce the count based on available CPUs and memory |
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

### Manual V3 migration

**Preview only**. Run this from the repository root to count selected files.
The preview includes existing V3 archives and leaves all ZIPs unchanged.

```bash
python convert_v3.py --offset 0 --limit 10
```

**In-place replacement**. Keep a backup before using `--apply`. The first
command below migrates a sample. Run the second separately if you want to
process the entire inventory, including files in alternate folders.

```bash
python convert_v3.py --apply --offset 0 --limit 10 --workers 2
python convert_v3.py --apply --workers 4
```

| Option | Effect |
| --- | --- |
| `--apply` | Enable replacement. Omit it for a count only. |
| `--offset N` | Start at zero-based position N in the sorted list of nonempty blocks. |
| `--limit N` | Select up to N blocks before skipping V3 files. Omit for all remaining blocks. |
| `--workers N` | Use N processes. Defaults to the CPU count capped at four. Use 1 for sequential processing. |

Each worker validates the source, generates and verifies a temporary V3
archive, then atomically replaces the original. Duplicate block paths
stop the run before replacement. The converter never commits or pushes.

- **Progress** shows converted, skipped and failed counts, estimated time
  remaining and net ZIP size savings in decimal MB for this run. The ETA
  appears after the first conversion. Redirect stderr with
  `2> migration.log` to capture periodic updates and error paths.
- **Resume** by repeating the command after Ctrl+C. Active workers may
  finish before exit. The converter recognizes V3 by layout and compression
  and skips those files without a full audit.
- **Failures** are reported per archive. Other blocks continue, and the
  command exits with status 1 if any failed. Inspect the reported paths,
  repair damaged sources and rerun. Use `python maintenance.py --check-all`
  for a separate, read-only integrity check of all indexed archives.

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

### V3 benchmark results

Run `python benchmark_v3.py` to measure V3 on the ranges below.
V1 and V2 rows are historical measurements. Each row
uses a fresh temporary million-number archive, one timed build including
full verification, and median lookup times over nine in-memory reads
per position, including decompression. Build times exclude migration
and verification of the original file.

| First number | Version | ZIP bytes | Build + verify (s) | First (ms) | Middle (ms) | Last (ms) |
|---:|:---|---:|---:|---:|---:|---:|
| 0 | V1 | 47,282 | 3.164 | 5.08 | 71.05 | 128.02 |
| 0 | V2 | 60,698 | 3.305 | 4.45 | 4.52 | 4.72 |
| 0 | V3 | 17,049 | 3.258 | 5.49 | 5.69 | 6.09 |
| 1,000,000,000 | V1 | 49,670 | 3.115 | 4.89 | 47.18 | 73.54 |
| 1,000,000,000 | V2 | 60,302 | 3.183 | 4.57 | 4.84 | 5.06 |
| 1,000,000,000 | V3 | 14,463 | 3.363 | 6.08 | 6.48 | 5.91 |
| 500,000,000,000 | V1 | 52,697 | 3.585 | 5.63 | 62.82 | 78.78 |
| 500,000,000,000 | V2 | 59,950 | 3.397 | 4.84 | 4.94 | 5.20 |
| 500,000,000,000 | V3 | 15,328 | 3.406 | 5.51 | 5.62 | 5.98 |

### CLI examples

Run these examples from the checkout. Maintenance commands require the project checkout. The repair command fills gaps only. Preview the operation before removing `--dry-run`.

```bash
python -m is_even_from_2026 check -13 2 42 --fetch
python -m is_even_from_2026 stats
python -m is_even_from_2026 repair --dry-run
python -m is_even_from_2026 generate --clean-parts --dry-run
python -m is_even_from_2026 audit --limit 16 --workers 2
python -m is_even_from_2026 benchmark 0 999999 --repeat 20 --memory
python -m is_even_from_2026 benchmark 0 999999 --repeat 20 --cold
python -m is_even_from_2026 benchmark --workers 1 2 4 --count 4 --width 100000
python benchmark_v3.py
```

- Repeated queries are warmed up unless `--cold` clears the application cache. OS caching is unaffected. Memory reporting covers traced Python allocations in the parent process only.
- Generation benchmarks create temporary archives and time verification too. Choose a width above 10,000 to exercise multiple V3 members. No historical archive is migrated automatically.
- Generation locks the checkout and audits new archives before publishing them. `--clean-parts` removes abandoned `parity-*.part` files only. Add `--verbose` to generation or sample audits for JSON log events.
- `generate --indexed` uses a local SQLite index keyed by directory timestamps. Omit the option after editing files in place. A dry run always scans the disk. Remove the ignored `.inventory.sqlite` in the archive root while idle to rebuild it on the next indexed run.
- `audit --check-all` reads every indexed ZIP and reports damaged files without rewriting them. This can take a very long time across hundreds of billions of entries. Use a small sample first. An ordinary inventory counts nonempty files without validating their contents.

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
| [convert_v3.py](convert_v3.py) | Manual V3 migration and progress reporting |
| [benchmark_v3.py](benchmark_v3.py) | Temporary V3 builds and lookup timings |
| [test_archives.py](tests/test_archives.py) · [test_conversion.py](tests/test_conversion.py) | Archive and migration tests |

Keep the block width and folder size compatible with existing archives. If you only want a smaller run, change `--count`.
