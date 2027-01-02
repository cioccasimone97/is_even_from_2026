"""Rebuild explicitly named parity archives after verifying replacements."""
import argparse
import os
import tempfile
from contextlib import nullcontext
from pathlib import Path

from is_even_from_2026.archive import audit
from is_even_from_2026.layout import DEFAULT, V4_LAYOUT, FINAL, PENDING
from is_even_from_2026.catalog import Catalog
from is_even_from_2026.locking import exclusive
from is_even_from_2026.writer import write_module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("starts", type=int, nargs="+")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    starts = list(dict.fromkeys(args.starts))
    with exclusive(DEFAULT.root.parent.parent) if args.apply else nullcontext():
        if (DEFAULT.root / PENDING).exists():
            parser.error("Finish the pending migration before repair")
        flat = (DEFAULT.root / FINAL).is_file()
        catalog = Catalog.scan(indexed=False) if flat else None
        for start in starts:
            if start < 0 or start % DEFAULT.width:
                parser.error(f"Invalid archive start: {start}")
            matches = list(DEFAULT.root.glob(f"*/{start}.zip"))
            modern = V4_LAYOUT.canonical(start // V4_LAYOUT.width)
            if not flat and start % V4_LAYOUT.width == 0 and modern.exists():
                matches.append(modern)
            if len(matches) != 1:
                parser.error(f"Expected one archive for {start}, found {len(matches)}")
            path = matches[0]
            width = V4_LAYOUT.width if path == modern else DEFAULT.width
            if flat and catalog.partial and start == catalog.last // 5 * V4_LAYOUT.width:
                width = catalog.partial * DEFAULT.width
            try:
                audit(path, width)
            except Exception as exc:
                print(f"{path.name}: audit failed ({type(exc).__name__}: {exc})")
            else:
                print(f"{path.name}: valid, skipped")
                continue
            if not args.apply:
                continue
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                write_module((start, width, Path(tmp)), v4=flat)
                replacement = Path(tmp) / path.name
                audit(replacement, width)
                os.replace(replacement, path)
            print(f"Repaired {path.name}")


if __name__ == "__main__":
    main()
