"""Time individual lookups without doing work at import time."""
import argparse
import time
import zipfile

from is_even_from_2026 import is_even

SAMPLES = (2, 13, 1_000_001, 5_000_000_000, 50_000_000_007, 101_999_000_000, 101_999_000_001)


import math
import statistics
import tempfile
import tracemalloc
from pathlib import Path

from is_even_from_2026 import clear_cache
from is_even_from_2026.writer import generate, write_module, PROFILES
from is_even_from_2026.archive import lookup


def throughput(workers, count, width):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        tasks = ((i * width, width, folder) for i in range(count))
        start = time.perf_counter()
        list(generate(tasks, workers))
        elapsed = time.perf_counter() - start
        size = sum(path.stat().st_size for path in folder.glob("*.zip"))
        print(f"workers={workers} entries/s={count * width / elapsed:.0f} "
              f"mean_zip_bytes={size / count:.0f}")


def compare(width):
    for version in (1, 2):
        for profile in PROFILES:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "0.zip"
                t = time.perf_counter()
                write_module((0, width, path.parent, version, profile))
                elapsed = time.perf_counter() - t
                with zipfile.ZipFile(path) as outer:
                    from io import BytesIO
                    with zipfile.ZipFile(BytesIO(outer.read("0.zip"))) as inner:
                        raw = sum(e.file_size for e in inner.infolist())
                size = path.stat().st_size
                t = time.perf_counter()
                with path.open("rb") as stream:
                    result = lookup(stream, 0, width - 1)
                latency = (time.perf_counter() - t) * 1000
                if result != ((width - 1) % 2 == 0):
                    raise ValueError("Lookup mismatch")
                print(f"V{version} {profile} bytes={size} ratio={raw/size:.2f} "
                      f"build_and_verify_s={elapsed:.3f} last_lookup_ms={latency:.2f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("numbers", nargs="*", type=int)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--cold", action="store_true")
    parser.add_argument("--memory", action="store_true")
    parser.add_argument("--workers", type=int, nargs="+")
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--width", type=int, default=10000)
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    if args.width > 1_000_000:
        parser.error("Maximum width is one million")
    if min(args.repeat, args.count, args.width) < 1:
        parser.error("Expected positive counts")
    if args.memory:
        tracemalloc.start()
    failed = False
    if args.compare:
        compare(args.width)
    elif args.workers:
        for workers in args.workers:
            throughput(workers, args.count, args.width)
    else:
        for number in args.numbers or SAMPLES:
            times = []
            try:
                if not args.cold and args.repeat > 1:
                    is_even(number, fetch=args.fetch)
                for _ in range(args.repeat):
                    if args.cold:
                        clear_cache()
                    start = time.perf_counter()
                    result = is_even(number, fetch=args.fetch)
                    times.append((time.perf_counter() - start) * 1000)
                    failed |= result != (number % 2 == 0)
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                print(f"{number}: {exc}")
                failed = True
                continue
            p95 = sorted(times)[math.ceil(len(times) * .95) - 1]
            print(f"{number} even={result} mean={statistics.mean(times):.4f} "
                  f"median={statistics.median(times):.4f} p95={p95:.4f} ms")
    if args.memory:
        print("Peak traced Python bytes (parent):", tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
