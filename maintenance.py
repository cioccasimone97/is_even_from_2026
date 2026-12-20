"""Inspect a full checkout. Writes metadata only with --refresh."""
import argparse
import logging
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
import os
import tempfile
from pathlib import Path

from is_even_from_2026.archive import audit
from is_even_from_2026.inventory import Inventory, check_checkout
from is_even_from_2026.layout import MANIFEST, locations, compact

README = Path(__file__).with_name("README.md")


def report(inventory, offset, checked):
    total = len(inventory.folders)
    first, _, _ = next(inventory.missing(1))
    return "\n\n".join([
        f"**{total:,} archives** · {total * inventory.layout.width:,} indexed nonnegative integers",
        f"First missing integer: {first:,} · Missing blocks below maximum: {inventory.holes:,}",
        f"Alternate locations: {len(inventory.alternate_locations()):,} · "
        f"Duplicate paths: {inventory.duplicates:,}",
        f"Last audit: {checked:,} existing archives passed (inventory offset {offset:,}).",
    ])


def replace_text(path, text):
    tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(text)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def refresh(inventory, summary):
    before, rest = README.read_text(encoding="utf-8").split("<!-- stats -->")
    _, after = rest.split("<!-- /stats -->")
    manifest = json.dumps(compact(inventory.alternate_locations()), separators=(",", ":"))
    replace_text(MANIFEST, manifest + "\n")
    locations.cache_clear()
    replace_text(README, before + "<!-- stats -->\n" + summary + "\n<!-- /stats -->" + after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--refresh", action="store_true", help="Update README and locations.json")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--check-all", action="store_true",
                        help="Report damaged ZIPs without modifying them")
    args = parser.parse_args()
    if args.check_all and args.refresh:
        parser.error("--check-all is read-only")
    if args.verbose:
        logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.workers < 1:
        parser.error("Expected positive workers")
    check_checkout()
    inventory = Inventory.scan()
    if not 0 <= args.offset < len(inventory.folders) or args.limit <= 0:
        parser.error("Choose an existing offset and positive limit in a full checkout")
    if args.check_all:
        failures = 0
        for path, error in inventory.invalid():
            print(f"{path}: {error}")
            failures += 1
        print(f"Checked {len(inventory.folders)} archives, {failures} invalid")
        if failures:
            raise SystemExit(1)
        return
    sample = sorted(inventory.folders)[args.offset:args.offset + args.limit]
    verify = partial(audit, width=inventory.layout.width)
    paths = map(inventory.path, sample)
    if args.workers == 1:
        for path in paths:
            verify(path)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for _ in pool.map(verify, paths, chunksize=4):
                pass
    summary = report(inventory, args.offset, len(sample))
    logging.info(json.dumps({"event": "audited", "count": len(sample), "offset": args.offset}))
    print(summary)
    if args.refresh:
        refresh(inventory, summary)


if __name__ == "__main__":
    main()
