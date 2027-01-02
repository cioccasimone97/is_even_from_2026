"""Inspect a full checkout. Writes metadata only with --refresh."""
import argparse
import logging
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
import json
import os
import tempfile
from pathlib import Path

from is_even_from_2026.catalog import Catalog, verify
from is_even_from_2026.inventory import check_checkout
from is_even_from_2026.layout import MANIFEST, locations, compact

README = Path(__file__).with_name("README.md")


def report(inventory, offset, checked):
    first = (inventory.last + 1) * inventory.old.layout.width
    if inventory.holes:
        first, _, _ = next(inventory.tasks(1, gaps_only=True))
    v3, v4 = inventory.old, inventory.new
    lines = [
        f"**{len(v3.folders):,} legacy and {len(v4.folders):,} V4 archives**",
        f"Indexed integers: {inventory.units * v3.layout.width:,}",
        f"First missing integer: {first:,} · Missing million-number blocks: {inventory.holes:,}",
        f"Alternate locations: {len(v3.alternate_locations()):,} · "
        f"Duplicate paths: {v3.duplicates + v4.duplicates:,}",
    ]
    if checked:
        lines.append(f"Sample: {checked:,} archives passed (offset {offset:,}).")
    return "\n\n".join(lines)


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
    manifest = json.dumps(compact(inventory.old.alternate_locations()), separators=(",", ":"))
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
    inventory = Catalog.scan(indexed=False)
    inventory.validate()
    if args.offset < 0 or args.limit <= 0:
        parser.error("Choose a nonnegative offset and positive limit")
    if args.check_all:
        failures = checked = 0
        for item in inventory.archives():
            checked += 1
            try:
                verify(item)
            except Exception as exc:
                print(f"{item[0]}: {exc}")
                failures += 1
        print(f"Checked {checked} archives, {failures} invalid")
        if failures:
            raise SystemExit(1)
        return
    sample = list(islice(inventory.archives(), args.offset, args.offset + args.limit))
    if not sample:
        parser.error("No archives at this offset")
    if args.workers == 1:
        for item in sample:
            verify(item)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(verify, sample, chunksize=4))
    summary = report(inventory, args.offset, len(sample))
    logging.info(json.dumps({"event": "audited", "count": len(sample), "offset": args.offset}))
    print(summary)
    if args.refresh:
        refresh(inventory, summary)


if __name__ == "__main__":
    main()
