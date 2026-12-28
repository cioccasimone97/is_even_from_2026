"""Benchmark V3 blocks without accessing the archive collection."""
from io import BytesIO
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from is_even_from_2026.archive import lookup
from is_even_from_2026.writer import write_module


def benchmark(start, width=1_000_000):
    with TemporaryDirectory() as tmp:
        before = perf_counter()
        write_module((start, width, Path(tmp)))
        elapsed = perf_counter() - before
        data = (Path(tmp) / f"{start}.zip").read_bytes()
    timings = []
    for n in (start, start + width // 2, start + width - 1):
        samples = []
        for _ in range(9):
            stream = BytesIO(data)
            before = perf_counter()
            result = lookup(stream, start, n)
            samples.append((perf_counter() - before) * 1000)
            if result != (n % 2 == 0):
                raise ValueError(f"Incorrect result for {n}")
        timings.append(median(samples))
    print(start, len(data), round(elapsed, 3),
          *(round(t, 2) for t in timings), flush=True)


if __name__ == "__main__":
    print("start bytes build_and_verify_s first_ms middle_ms last_ms")
    for first in (0, 1_000_000_000, 500_000_000_000):
        benchmark(first)
