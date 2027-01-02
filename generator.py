"""Generate V4 archives or explicitly migrate existing groups."""
import argparse
import logging
import json
from contextlib import nullcontext
from is_even_from_2026.locking import exclusive
import os
import subprocess

from is_even_from_2026.session import plan, verify_next
from is_even_from_2026.catalog import Catalog
from is_even_from_2026.migration import migrate
from is_even_from_2026.config_generator import files_to_generate
from is_even_from_2026.inventory import Inventory, check_checkout
from is_even_from_2026.layout import DEFAULT, Layout, PENDING
from is_even_from_2026.finalize import finalize
from is_even_from_2026.writer import generate, write_module

ROOT = DEFAULT.root.parent.parent
COMMIT_BATCH_SIZE = 25_000


def missing_modules(base, count, width, per_folder):
    return Inventory.scan(Layout(base, width, per_folder)).missing(count)


def publish(starts):
    """Limit both staging and commit to the files produced by this invocation."""
    paths = [(n if hasattr(n, "relative_to") else DEFAULT.canonical(n // DEFAULT.width))
             .relative_to(ROOT) for n in starts]
    options = ["--pathspec-from-file=-", "--pathspec-file-nul"]
    for offset in range(0, len(paths), COMMIT_BATCH_SIZE):
        batch = paths[offset:offset + COMMIT_BATCH_SIZE]
        data = b"".join(p.as_posix().encode() + b"\0" for p in batch)
        subprocess.run(["git", "add", *options], cwd=ROOT, input=data, check=True)
        subprocess.run(
            ["git", "commit", "--only", "-m", f"Generate {len(batch)} parity archives", *options],
            cwd=ROOT, input=data, check=True,
        )
    if paths:
        subprocess.run(["git", "push"], cwd=ROOT, check=True)


def generate_progressive_modules(do_commit=False, *, count=files_to_generate,
                                 workers=None, gaps_only=False, dry_run=False, indexed=False):
    check_checkout()
    if count < 0:
        raise ValueError("Count must be nonnegative")
    with nullcontext() if dry_run else exclusive(ROOT):
        catalog = Catalog.scan(indexed=not dry_run)
        catalog.validate(realign=True)
        state = ROOT / ".parity"
        checkpoint = state / f"generation-{count}-{int(gaps_only)}.json"
        tasks = plan(catalog, count, gaps_only, checkpoint, dry_run)
        if dry_run:
            for _, _, src, dest in catalog.moves():
                print(f"Move {src} -> {dest}")
            for start, _, folder in tasks:
                print(folder / f"{start}.zip")
            return
        if not tasks:
            checkpoint.unlink(missing_ok=True)
            print("No archives to generate.")
            return
        catalog.align()
        verify_next(catalog, state)
        paths = {start: folder / f"{start}.zip" for start, _, folder in tasks}
        extended = []
        if catalog.partial:
            start = (catalog.last // 5) * catalog.new.layout.width
            if start in paths:
                from is_even_from_2026.writer import extend_tail
                extend_tail(paths[start], catalog.partial * catalog.old.layout.width,
                            catalog.new.layout.width)
                tasks = [task for task in tasks if task[0] != start]
                extended.append(start)
        results = generate(tasks, default_workers() if workers is None else workers)
        try:
            from tqdm import tqdm
        except ImportError:
            starts = list(results)
        else:
            starts = list(tqdm(results, total=len(tasks), unit="archive"))
        starts.extend(extended)
        logging.info(json.dumps({"event": "generated", "count": len(starts)}))
        update_metadata()
        checkpoint.unlink(missing_ok=True)
        if do_commit:
            publish([paths[n] for n in starts])


def update_metadata():
    from maintenance import refresh, report
    catalog = Catalog.scan()
    refresh(catalog, report(catalog, 0, 0))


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
    parser.add_argument("--indexed", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--count", type=int, help="Limit output groups or generated files")
    parser.add_argument("--migrate", action="store_true",
                        help="Merge V3 groups using worker processes and promote completed folders")
    parser.add_argument("--workers", "--threads", type=int, help="Worker processes (--threads is a compatibility alias)")
    parser.add_argument("--gaps-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--commit", action="store_true", help="Commit and push generated files")
    parser.add_argument("--clean-parts", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be positive")
    if args.count is not None and args.count < 0:
        parser.error("--count must be nonnegative")
    if args.migrate:
        if args.commit or args.gaps_only or args.clean_parts:
            parser.error("--migrate cannot publish, fill gaps or clean temporary files")
        check_checkout()
        with nullcontext() if args.dry_run else exclusive(ROOT):
            backup = ROOT / ".parity" / "v3-backup"
            pending = DEFAULT.root / PENDING
            if pending.exists():
                if args.dry_run or args.count == 0:
                    print("Finalization pending.")
                    return
                finalize(DEFAULT, backup)
                update_metadata()
                return
            catalog = Catalog.scan(indexed=not args.dry_run)
            try:
                migrate(catalog, backup, args.workers or default_workers(), args.count, args.dry_run)
                if not args.dry_run and args.count != 0:
                    finalize(DEFAULT, backup)
            finally:
                if not args.dry_run and args.count != 0 and not pending.exists():
                    update_metadata()
        return
    if args.count is None:
        args.count = files_to_generate
    if args.verbose:
        logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.clean_parts:
        check_checkout()
        with nullcontext() if args.dry_run else exclusive(ROOT):
            for part in DEFAULT.root.rglob("parity-*.part"):
                print(part)
                if not args.dry_run:
                    part.unlink()
        return
    generate_progressive_modules(args.commit, count=args.count, workers=args.workers,
                                 gaps_only=args.gaps_only, dry_run=args.dry_run, indexed=args.indexed)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Interrupted. Rerun the same command to continue.")
        raise SystemExit(130)
