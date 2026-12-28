"""Preview the migration by default. Only --apply replaces archives."""
import argparse
import os
import signal
import sys
import tempfile
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import dataclass
from time import monotonic
import zipfile
from pathlib import Path

from is_even_from_2026.archive import V2, audit, inner_zip
from is_even_from_2026.inventory import Inventory, check_checkout
from is_even_from_2026.layout import DEFAULT
from is_even_from_2026.locking import exclusive
from is_even_from_2026.writer import write_module


def is_v3(path):
    with zipfile.ZipFile(path) as outer:
        if outer.getinfo(path.name).compress_type != zipfile.ZIP_LZMA:
            return False
    with path.open("rb") as stream, inner_zip(stream, int(path.stem)) as inner:
        return inner.comment == V2 and all(
            entry.compress_type == zipfile.ZIP_DEFLATED for entry in inner.infolist()
        )


def convert(path, width):
    if is_v3(path):
        return None
    original = path.stat().st_size
    audit(path, width)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        # The writer audits every generated line before publication.
        write_module((int(path.stem), width, Path(tmp)))
        replacement = Path(tmp) / path.name
        saved = original - replacement.stat().st_size
        os.replace(replacement, path)
    return saved


def process_archive(path, width):
    try:
        return convert(path, width), None
    except Exception as exc:
        # Keep individual archive failures separate from pool failures.
        return None, f"{path}: {type(exc).__name__}: {exc}"


def init_worker():
    # Let the parent stop submission and drain active atomic replacements.
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def results(paths, width, workers):
    if workers == 1:
        for path in paths:
            yield process_archive(path, width)
        return
    paths = iter(paths)
    with ProcessPoolExecutor(workers, initializer=init_worker) as pool:
        pending = set()
        try:
            while True:
                while len(pending) < workers * 2:
                    path = next(paths, None)
                    if path is None:
                        break
                    pending.add(pool.submit(process_archive, path, width))
                if not pending:
                    return
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    yield future.result()
        finally:
            for future in pending:
                future.cancel()


@dataclass
class Stats:
    converted: int = 0
    skipped: int = 0
    failed: int = 0
    saved: int = 0

    def record(self, saved, error):
        if error:
            self.failed += 1
            print(f"\n{error}", file=sys.stderr, flush=True)
        elif saved is None:
            self.skipped += 1
        else:
            self.converted += 1
            self.saved += saved

    def progress(self, total, elapsed):
        count = self.converted + self.skipped + self.failed
        filled = 20 * count // total
        bar = "#" * filled + "-" * (20 - filled)
        # Already converted files are much quicker to inspect than to rebuild.
        eta = "--"
        if count == total or self.converted:
            seconds = round(elapsed * (total - count) / max(self.converted, 1))
            hours, seconds = divmod(seconds, 3600)
            minutes, seconds = divmod(seconds, 60)
            eta = f"{hours:02}:{minutes:02}:{seconds:02}"
        return (f"[{bar}] {count}/{total} ETA {eta} converted={self.converted} "
                f"skipped={self.skipped} failed={self.failed} saved={self.saved / 1e6:.3f} MB")


def run(paths, total, width, workers):
    stats = Stats()
    start = monotonic()
    last = start - 1
    interactive = sys.stderr.isatty()
    for saved, error in results(paths, width, min(total, workers)):
        stats.record(saved, error)
        now = monotonic()
        if now - last >= (0.25 if interactive else 30):
            print(stats.progress(total, now - start), file=sys.stderr,
                  end="\r" if interactive else "\n", flush=True)
            last = now
    print(stats.progress(total, monotonic() - start), file=sys.stderr)
    return int(stats.failed > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--apply", action="store_true", help="Replace files in place")
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1),
                        help="Parallel processes (default: %(default)s)")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.workers < 1 or (os.name == "nt" and args.workers > 61):
        parser.error("Use a positive worker count (maximum 61 on Windows)")
    if args.offset < 0 or (args.limit is not None and args.limit < 1):
        parser.error("Use a nonnegative offset and a positive limit")
    check_checkout()
    with exclusive(DEFAULT.root.parent.parent):
        inventory = Inventory.scan()
        if inventory.duplicates:
            parser.error("Resolve duplicate blocks before conversion")
        indices = sorted(inventory.folders)[args.offset:]
        indices = indices[:args.limit]
        print(f"Selected {len(indices)} nonempty archives (including any V3 files)")
        if not args.apply:
            print("Preview only. No archives changed.")
            return
        if not indices:
            return 0
        try:
            return run(map(inventory.path, indices), len(indices),
                       inventory.layout.width, args.workers)
        except KeyboardInterrupt:
            print("\nInterrupted. Repeat the command to resume.", file=sys.stderr)
            return 130


if __name__ == "__main__":
    raise SystemExit(main())
