"""Manual, restartable V3 to V4 migration. No source is deleted."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
from itertools import islice

from .archive import BLOCK, SEGMENTED, V4, audit, inner_zip
from .writer import publish_archive


def migrate_group(catalog, job, backup):
    group, paths = job
    old, new = catalog.old.layout, catalog.new.layout
    start = group * new.width
    target = new.canonical(group)
    if old.width % BLOCK:
        raise ValueError("Source width must contain whole segments")
    saved = []
    with ExitStack() as stack:
        members = {}
        for path in paths:
            base = int(path.stem)
            dest = backup / path.relative_to(old.root)
            if dest.exists() or path.is_symlink():
                raise FileExistsError(dest)
            stamp = path.stat()
            saved.append((path, dest, stamp))
            stream = stack.enter_context(path.open("rb"))
            source = stack.enter_context(inner_zip(stream, base))
            if source.comment not in SEGMENTED or len(source.infolist()) != old.width // BLOCK:
                raise ValueError(f"Expected a complete segmented source: {path}")
            for name in source.namelist():
                members[name] = source

        def emit(out, first, width):
            name = f"{first}.py"
            out.write(members[name].read(name))

        if target.exists():
            # A previous run may have stopped between publication and backup.
            audit(target, new.width)
            with target.open("rb") as stream, inner_zip(stream, start) as existing:
                if existing.comment != V4:
                    raise ValueError(f"Unexpected destination format: {target}")
                for name, source in members.items():
                    if source.read(name) != existing.read(name):
                        raise ValueError(f"Conflicting source segment: {name}")
        else:
            if len(paths) != 5:
                raise ValueError("Incomplete migration group")
            publish_archive(start, new.width, target.parent, emit, True)

    for path, dest, stamp in saved:
        current = path.stat()
        if (stamp.st_ino, stamp.st_size, stamp.st_mtime_ns) != (
                current.st_ino, current.st_size, current.st_mtime_ns):
            raise RuntimeError(f"Source changed during migration: {path}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            raise FileExistsError(dest)
        path.rename(dest)
    return target


def migrate(catalog, backup, workers, limit=None, dry_run=False):
    catalog.validate()
    if workers < 1 or (limit is not None and limit < 0):
        raise ValueError("Invalid worker count or limit")
    jobs = islice(catalog.migrations(), limit)
    total = sum(1 for _ in islice(catalog.migrations(), limit))
    print(f"{total} eligible groups, {workers} threads", flush=True)
    if dry_run:
        for group, paths in jobs:
            print(f"{len(paths)} sources -> {catalog.new.layout.canonical(group)}")
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = set()
        done = 0
        try:
            while True:
                for job in islice(jobs, workers - len(pending)):
                    pending.add(pool.submit(migrate_group, catalog, job, backup))
                if not pending:
                    break
                finished, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in finished:
                    target = future.result()
                    done += 1
                    print(f"[{done}/{total}] Verified {target}", flush=True)
        finally:
            for future in pending:
                future.cancel()
    print(f"Completed {done} groups. Backup: {backup}")
