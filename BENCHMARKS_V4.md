# V4 storage experiment

These are local measurements on D: (Windows, 4096-byte allocation units, Python 3.12.10).
The production reader has stricter size and member limits. Only the benchmark reader
accepts the larger samples. No production archives were updated.

## Reproduction

Use a fresh checkout with the V3 files for the range starting at 500,000,000,000
through 500,049,999,999. Move the three CSVs aside first. Scripts use exclusive
creation to protect existing results. Run from the repository root on Python 3.11+.

    python -B benchmark_v4.py
    python -B benchmark_offsets.py
    python -B benchmark_folders.py

The main run uses six concurrent processes, one job per process. Other probes
overlapped part of the run. Timings reflect machine load, not isolated latency.
Each job builds one double ZIP (outer LZMA, inner DEFLATE 6), checks every line
using the production verifier, then measures five in-memory lookups per position.
The middle probe is halfway through a segment near the archive midpoint.
Each lookup decompresses the outer layer, parses the inner directory and searches
one segment. It bypasses the result cache, disk access and production size guards.
Peak working set includes Python, compression, verification and reads in one worker.

Rows with conversion=1 read real V3 files and recompress their existing source
segments without regenerating the conditions. Build time excludes the subsequent
full audit. These tests do not measure a raw compressed member copy or Git migration.
For the early rows, Windows returned logical sizes through GetCompressedFileSizeW.
Allocation was rechecked with GetFileInformationByHandleEx on temporary files
of identical lengths on the same volume. The script now uses that API directly.

The offsets run measures sizes only for four additional starts. Equal weighting
of the five starts illustrates variability and does not estimate the whole corpus.
Folder tests progressively populate one temporary directory with one-byte files
using realistic names. Each figure is the median of seven warm scans after one
warm-up. The metadata scan checks file type and nonzero size. It does not open
ZIP contents, measure Git or time a complete inventory rebuild.

## Results at 500 billion, segments of 10,000

| Millions | Allocated KiB/M | Build s | Audit s | Middle ms | Peak MiB | Conversion s | Conversion audit s |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 16.0 | 1.817 | 4.468 | 12.427 | 67.477 | 1.002 | 5.789 | 
| 2 | 14.0 | 3.16 | 9.239 | 24.645 | 90.762 | 2.025 | 10.453 | 
| 5 | 8.0 | 8.12 | 24.581 | 44.602 | 121.0 | 5.326 | 27.092 | 
| 10 | 7.2 | 16.581 | 55.218 | 80.066 | 121.535 | 10.475 | 52.061 | 
| 20 | 6.6 | 39.177 | 108.281 | 163.261 | 193.238 | 19.997 | 100.336 | 
| 50 | 5.92 | 94.095 | 248.423 | 271.337 | 428.441 | 51.203 | 169.089 | 

## Mean allocated KiB per million across five starts

- 1 M with 10,000 per segment: 16.80
- 2 M with 10,000 per segment: 13.20
- 5 M with 10,000 per segment: 8.00
- 10 M with 10,000 per segment: 6.72

