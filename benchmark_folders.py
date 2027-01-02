"""Measure directory listing and metadata scan time on the checkout volume."""
import csv
import os
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter as clock


def scan(root, metadata):
    t = clock()
    with os.scandir(root) as files:
        count = sum(1 for f in files if f.name.endswith('.zip') and
                    (not metadata or (f.is_file() and f.stat().st_size)))
    return count, (clock() - t) * 1000


def main():
    with open('benchmark_folders.csv', 'x', newline='') as out, tempfile.TemporaryDirectory(dir='.') as tmp:
        writer = csv.writer(out)
        writer.writerow(['files', 'list_ms', 'stat_ms'])
        previous = 0
        for size in (1000, 5000, 10000, 25000, 50000, 100000):
            for i in range(previous, size):
                (Path(tmp) / f'{500000000000 + i * 1000000}.zip').write_bytes(b'x')
            previous = size
            row = [size]
            for metadata in (False, True):
                samples = [scan(tmp, metadata) for _ in range(8)]
                if any(n != size for n, _ in samples):
                    raise ValueError('File count mismatch')
                row.append(round(median(t for _, t in samples[1:]), 3))
            print(row, flush=True)
            writer.writerow(row)
            out.flush()


if __name__ == '__main__':
    main()
