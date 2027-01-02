# is_even_from_2026 🚀

One question. Two ZIP files. Up to five million `if` statements.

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

**Offline by default.** Call `is_even(42)` when the required ZIP is already present. With `fetch=True`, a missing ZIP is requested from GitHub and cached in memory. Transient errors get up to three attempts. The request reveals the requested archive range to GitHub.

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

## V4 storage and lookup

A V4 file covers 5,000,000 integers. Each numbered folder holds 10,000 V4 files,
so folder boundaries stay at 50 billion integers. The LZMA outer ZIP wraps a
DEFLATE ZIP containing 500 Python text segments of 10,000 conditions each.
The inner ZIP comment is `parity-v4`. Generated code is never executed.

After promotion the reader uses `number_modules/0/0.zip` for `is_even(-1_234_567)`.
During migration it checks `number_modules/v4/0/0.zip` first,
then the V3 path `number_modules/0/1000000.zip` and historical folder map.
It reads `1230000.py` for segmented files. Single-module ZIPs remain readable.
With fetching enabled, a remote legacy 404 triggers a V4 request.

```python
from is_even_from_2026 import ParityEngine

engine = ParityEngine(fetch=True, workers=4, cache_dir=".parity/downloads")
print(engine.is_odd(-13))
print(engine.is_even_many([2, 13, 2]))
```

Each engine owns an independent memory cache. Optional downloads persist for
five minutes of reuse. Use a dedicated cache directory outside number_modules.
Expired files are replaced on demand. Clearing the RAM cache leaves disk files intact.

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
**783,323 legacy and 951 V4 archives**

Indexed integers: 788,078,000,000

First missing integer: 788,078,000,000 · Missing million-number blocks: 0

Alternate locations: 546 · Duplicate paths: 0
<!-- /stats -->

## Manual maintenance

Use a full checkout. Generation and migration refresh this inventory and
`locations.json`. Read-only previews skip the SQLite index and all writes.

### Manual V4 migration

```bash
python generator.py --migrate --threads 4 --count 2 --dry-run
python generator.py --migrate --threads 4 --count 2
python generator.py --migrate --threads 4
```

Only `--migrate` starts conversion. Both `--workers 12` and the older
`--threads 12` select 12 independent Python worker processes. Each handles
one aligned group of five segmented legacy ZIPs. The parent reports ZIPs per
hour and remaining time based on completed groups. Canonical segments are
verified byte for byte against all expected lines. Other formatting falls back
to the original line parser. Publication is atomic.

During conversion the new files live in `number_modules/v4/<folder>/`.
Original files move to `.parity/v3-backup/<original-folder>/`. Existing identical
backups are retained and the extra copy goes under `repeated/`. Conflicting
backups stop the run. Keep enough free space for both collections. Migration
never commits or pushes. Avoid other file operations or Git switches while running.

Ctrl+C stops scheduling and lets active workers finish. Rerun the same command
to resume. `--count` limits full groups per invocation. When no full group
remains, migration checks for gaps and converts any contiguous tail into one
partial V4 file. The next normal generation extends that file before starting
new groups. In this snapshot the final partial ZIP covers three million numbers.

Finalization automatically promotes numbered folders to `number_modules/<folder>/`
and removes the empty staging directory. Keep `number_modules/layout-v4.json`
with the ZIPs, including in Git. If promotion is interrupted, rerun
`python generator.py --migrate` to finish using the pending journal.
A dry run never changes files or promotes folders.

See [benchmark results](BENCHMARKS_V4.md) for the trade-offs.

### Generation

```bash
python generator.py
python generator.py --count 10 --workers 4
```

Generation checks both layouts, realigns misplaced legacy files and audits one
existing archive per run on a rotating basis. A failed data check triggers
verified replacement with the damaged original retained in `.parity/damaged/`.
Each newly written ZIP receives a full audit. Repeat an interrupted generation
with the same count and gap mode to resume its original range. The default
batch is 400 files. Both migration and generation use worker processes.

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
| `--count N` | Generate at most N archives. The default of 400 can produce two billion entries |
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
per position, including decompression.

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
python generator.py --clean-parts --dry-run
python -m is_even_from_2026 audit --limit 16 --workers 2
python -m is_even_from_2026 benchmark 0 999999 --repeat 20 --memory
python -m is_even_from_2026 benchmark 0 999999 --repeat 20 --cold
python -m is_even_from_2026 benchmark --workers 1 2 4 --count 4 --width 100000
python benchmark_v3.py
```

- Repeated queries are warmed up unless `--cold` clears the application cache. OS caching is unaffected. Memory reporting covers traced Python allocations in the parent process only.
- Generation benchmarks create temporary archives and time verification too. Choose a width above 10,000 to exercise multiple V3 members.
- Generation locks the checkout and audits new archives before publishing them. `--clean-parts` removes abandoned `parity-*.part` files only. Add `--verbose` to generation or sample audits for JSON log events.
- SQLite indexing is automatic. The inventory compares the live nonempty file names with the index. Dry runs use only the filesystem.
- `audit --check-all` reads every indexed ZIP and reports damaged files without rewriting them. This can take a very long time across hundreds of billions of entries. Use a small sample first. An ordinary inventory counts nonempty files without validating their contents.

## Project map

| File | Responsibility |
| --- | --- |
| [`__init__.py`](is_even_from_2026/__init__.py) | Public API |
| [engine.py](is_even_from_2026/engine.py) | Mixed reads, downloads and batch queries |
| [catalog.py](is_even_from_2026/catalog.py) | Combined coverage, placement and planning |
| [migration.py](is_even_from_2026/migration.py) | Threaded migration and backup recovery |
| [session.py](is_even_from_2026/session.py) | Generation checkpoints and rotating audits |
| [layout.py](is_even_from_2026/layout.py) | Block boundaries and historical paths |
| [archive.py](is_even_from_2026/archive.py) | Nested ZIP reading and full-block validation |
| [inventory.py](is_even_from_2026/inventory.py) | Gap detection and duplicate counting |
| [writer.py](is_even_from_2026/writer.py) | Bounded parallel generation and atomic writes |
| [config_generator.py](is_even_from_2026/config_generator.py) | Archive format constants and default batch size |
| [generator.py](generator.py) · [maintenance.py](maintenance.py) · [prova.py](prova.py) | Manual commands |
| [benchmark_v3.py](benchmark_v3.py) | Temporary V3 builds and lookup timings |
| [test_archives.py](tests/test_archives.py) | Archive tests |

Keep the block width and folder size compatible with existing archives. If you only want a smaller run, change `--count`.
