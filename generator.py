"""Generate archives manually from a full checkout."""
import argparse
import logging
import json
from contextlib import nullcontext
from is_even_from_2026.locking import exclusive
import os
import subprocess

from is_even_from_2026.config_generator import files_to_generate
from is_even_from_2026.inventory import Inventory, check_checkout
from is_even_from_2026.layout import DEFAULT, Layout
from is_even_from_2026.writer import generate, write_module, PROFILES

ROOT = DEFAULT.root.parent.parent


def missing_modules(base, count, width, per_folder):
    return Inventory.scan(Layout(base, width, per_folder)).missing(count)


def publish(starts):
    """Limit both staging and commit to the files produced by this invocation."""
    paths = [DEFAULT.canonical(n // DEFAULT.width).relative_to(ROOT) for n in starts]
    data = b"".join(p.as_posix().encode() + b"\0" for p in paths)
    options = ["--pathspec-from-file=-", "--pathspec-file-nul"]
    subprocess.run(["git", "add", *options], cwd=ROOT, input=data, check=True)
    subprocess.run(
        ["git", "commit", "--only", "-m", f"Generate {len(paths)} parity archives", *options],
        cwd=ROOT, input=data, check=True,
    )
    subprocess.run(["git", "push"], cwd=ROOT, check=True)


def generate_progressive_modules(do_commit=False, *, count=files_to_generate,
                                 workers=None, gaps_only=False, dry_run=False, indexed=False, version=1, profile="default"):
    check_checkout()
    if count < 0:
        raise ValueError("Count must be nonnegative")
    with nullcontext() if dry_run else exclusive(ROOT):
        inventory = Inventory.scan(indexed=indexed and not dry_run)
        if gaps_only:
            count = min(count, inventory.holes)
        tasks = inventory.missing(count)
        if dry_run:
            for start, _, folder in tasks:
                print(folder / f"{start}.zip")
            return
        if not count:
            print("No archives to generate.")
            return


        if workers is None:
            workers = default_workers()
        results = generate(((*task, version, profile) for task in tasks), workers)
        try:
            from tqdm import tqdm
        except ImportError:
            starts = list(results)
        else:
            starts = list(tqdm(results, total=count, unit="archive"))
        logging.info(json.dumps({"event": "generated", "count": len(starts), "workers": workers}))
        if do_commit:
            publish(starts)


def default_workers():
    cpus = os.cpu_count() or 1
    try:
        cpus = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        pass
    try:
        memory = os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        return max(1, min(8, cpus, memory // (128 * 1024 ** 2)))
    except (AttributeError, OSError, ValueError):
        return min(8, cpus)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, default="default")
    parser.add_argument("--format", type=int, choices=(1, 2), default=1)
    parser.add_argument("--indexed", action="store_true")
    parser.add_argument("--count", type=int, default=files_to_generate)
    parser.add_argument("--workers", type=int)
    parser.add_argument("--gaps-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--commit", action="store_true", help="Commit and push generated files")
    parser.add_argument("--clean-parts", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    if args.verbose:
        logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.clean_parts:
        check_checkout()
        with nullcontext() if args.dry_run else exclusive(ROOT):
            for part in DEFAULT.root.glob("*/parity-*.part"):
                print(part)
                if not args.dry_run:
                    part.unlink()
        return
    generate_progressive_modules(args.commit, count=args.count, workers=args.workers,
                                 gaps_only=args.gaps_only, dry_run=args.dry_run, indexed=args.indexed, version=args.format, profile=args.profile)


if __name__ == "__main__":
    main()
