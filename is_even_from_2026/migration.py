"""Manual, restartable V3 to V4 migration. No source is deleted."""
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import ExitStack
import signal
import struct
import zipfile
from uuid import uuid4
from time import monotonic
from itertools import islice

from .archive import BLOCK, SEGMENTED, V4, audit, inner_zip
from .writer import publish_archive


def _compressed_parts(sources):
    """Join canonical ZIP32 records, adjusting only central-directory offsets.

    Preserve the compressed payloads, CRCs and data descriptors. For any
    nonstandard layout use the ordinary ZipFile reader and writer instead.
    The published result still has to pass the complete archive audit.
    """
    parts = []
    directory = bytearray()
    base = count = 0
    for source in sources:
        raw = source.fp.getvalue()
        end = len(raw) - 22 - len(source.comment)
        if end < 0:
            return None
        signature, disk, first, n, total, size, offset, comment = struct.unpack_from(
            "<4s4H2IH", raw, end)
        if (signature != b"PK\x05\x06" or disk or first or n != total
                or n != len(source.infolist()) or offset + size != end
                or comment != len(source.comment)):
            return None
        cursor = offset
        local = 0
        for info in source.infolist():
            name = info.filename.encode("ascii")
            length = 46 + len(name)
            record = bytearray(raw[cursor:cursor + length])
            if (info.compress_type != zipfile.ZIP_DEFLATED or info.flag_bits != 8
                    or info.extra or info.comment or len(record) != length
                    or record[:4] != b"PK\x01\x02" or record[46:] != name
                    or info.header_offset != local
                    or struct.unpack_from("<I", record, 42)[0] != local
                    or raw[local:local + 4] != b"PK\x03\x04"
                    or raw[local + 30:local + 30 + len(name)] != name):
                return None
            struct.pack_into("<I", record, 42, base + local)
            directory.extend(record)
            cursor += length
            local += 30 + len(name) + info.compress_size
            descriptor = struct.pack("<4sIII", b"PK\x07\x08", info.CRC,
                                     info.compress_size, info.file_size)
            if raw[local:local + 16] != descriptor:
                return None
            local += 16
        if cursor != end or local != offset:
            return None
        parts.append(memoryview(raw)[:offset])
        base += offset
        count += n
    parts.append(directory)
    parts.append(struct.pack("<4s4H2IH", b"PK\x05\x06", 0, 0, count, count,
                             len(directory), base, len(V4)) + V4)
    return parts


def migrate_group(old, new, job, backup, tail_width=None):
    group, paths = job
    start = group * new.width
    target = new.canonical(group)
    width = tail_width or new.width
    if old.width % BLOCK:
        raise ValueError("Source width must contain whole segments")
    saved = []
    with ExitStack() as stack:
        members = {}
        for path in paths:
            base = int(path.stem)
            dest = backup / path.relative_to(old.root)
            if dest.exists() and not dest.is_symlink() and not path.is_symlink():
                if dest.read_bytes() == path.read_bytes():
                    dest = backup / "repeated" / uuid4().hex / path.relative_to(old.root)
            if dest.exists() or dest.is_symlink() or path.is_symlink():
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
            audit(target, width)
            with target.open("rb") as stream, inner_zip(stream, start) as existing:
                if existing.comment != V4:
                    raise ValueError(f"Unexpected destination format: {target}")
                for name, source in members.items():
                    if source.read(name) != existing.read(name):
                        raise ValueError(f"Conflicting source segment: {name}")
        else:
            if len(paths) * old.width != width:
                raise ValueError("Incomplete migration group")
            sources = list(dict.fromkeys(members.values()))
            publish_archive(start, width, target.parent, emit, True,
                            compressed=_compressed_parts(sources))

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


def _worker_init():
    # Let the parent stop scheduling. Running workers finish their atomic writes.
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def migrate(catalog, backup, workers, limit=None, dry_run=False):
    catalog.validate()
    if workers < 1 or (limit is not None and limit < 0):
        raise ValueError("Invalid worker count or limit")
    jobs = islice(catalog.migrations(), limit)
    total = sum(1 for _ in islice(catalog.groups(), limit))
    print(f"{total} eligible groups, {workers} processes", flush=True)
    if dry_run:
        for group, paths in jobs:
            print(f"{len(paths)} sources -> {catalog.new.layout.canonical(group)}")
        return
    if not total:
        return
    layouts = catalog.old.layout, catalog.new.layout
    started = monotonic()

    def progress(done, target):
        rate = done * 3600 / max(monotonic() - started, 0.001)
        print(f"[{done}/{total}] {rate:.1f} ZIP/h | ETA {(total-done)/rate:.2f} h | {target}", flush=True)

    if workers == 1:
        for done, job in enumerate(jobs, 1):
            progress(done, migrate_group(*layouts, job, backup))
        return
    with ProcessPoolExecutor(max_workers=min(workers, total), initializer=_worker_init) as pool:
        pending = set()
        done = 0
        try:
            while True:
                for job in islice(jobs, workers - len(pending)):
                    pending.add(pool.submit(migrate_group, *layouts, job, backup))
                if not pending:
                    break
                finished, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in finished:
                    target = future.result()
                    done += 1
                    progress(done, target)
        finally:
            for future in pending:
                future.cancel()
    print(f"Completed {done} groups. Backup: {backup}")
