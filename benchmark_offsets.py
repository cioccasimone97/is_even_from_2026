"""Compare disk usage at additional offsets using the same nested ZIP writer."""
import csv
import tempfile
from pathlib import Path
import benchmark_v4 as bench


def main():
    with tempfile.TemporaryDirectory(dir='.') as tmp, open(
            'benchmark_offsets.csv', 'x', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['start', 'millions', 'block', 'bytes', 'allocated'])
        for start in (0, 1000000000, 123450000000, 780000000000):
            bench.START = start
            for m, block in ((1, 10000), (1, 5000), (2, 5000), (2, 10000),
                             (5, 10000), (5, 50000), (10, 10000)):
                path = Path(tmp) / 'sample.zip'
                bench.build(path, m * bench.M, block, False)
                row = [start, m, block, path.stat().st_size, bench.allocated(path)]
                writer.writerow(row)
                out.flush()
                print(row, flush=True)


if __name__ == '__main__':
    main()
