"""Time individual lookups without doing work at import time."""
import argparse
import time
import zipfile

from is_even_from_2026 import is_even

SAMPLES = (2, 13, 1_000_001, 5_000_000_000, 50_000_000_007, 101_999_000_000, 101_999_000_001)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("numbers", nargs="*", type=int)
    parser.add_argument("--fetch", action="store_true", help="Allow requests to GitHub")
    args = parser.parse_args()
    failed = False
    for number in args.numbers or SAMPLES:
        start = time.perf_counter()
        try:
            result = is_even(number, fetch=args.fetch)
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            print(f"{number}: {exc}")
            failed = True
            continue
        elapsed = (time.perf_counter() - start) * 1000
        print(f"{number:>16}  even={str(result):5}  {elapsed:9.2f} ms")
        failed |= result != (number % 2 == 0)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
