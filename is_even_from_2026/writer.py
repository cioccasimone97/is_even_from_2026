"""Bounded generation with atomic publication of each completed archive."""
import os
import tempfile
import zipfile
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from .archive import HEADER, audit, V2, V4, BLOCK
from .config_generator import v4_step


def _write_source(source, start, width):
    source.write(HEADER)
    end = start + width
    for first in range(start, end, 4096):
        chunk = b"".join(
            b"    if number == %d: return %s\n" % (i, b"False" if i & 1 else b"True")
            for i in range(first, min(first + 4096, end))
        )
        source.write(chunk)


def write_module(task, *, v4=False):
    """Stream both compression layers and publish only a completed archive."""
    start, width, directory = task
    return publish_archive(start, width, directory, _write_source, v4 or width == v4_step)


def publish_archive(start, width, directory, emit, v4, *, compressed=None):
    """Stage, verify all expected entries, then expose the complete file."""
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{start}.zip"
    target = directory / name
    if target.exists() and target.stat().st_size:
        raise FileExistsError(target)
    tmp = tempfile.NamedTemporaryFile(dir=directory, prefix="parity-", suffix=".part", delete=False)
    try:
        with tmp, zipfile.ZipFile(tmp, "w", zipfile.ZIP_LZMA) as outer:
            with outer.open(name, "w") as stream:
                if compressed is not None:
                    for part in compressed:
                        stream.write(part)
                else:
                    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as inner:
                        inner.comment = V4 if v4 else V2
                        for first in range(start, start + width, BLOCK):
                            with inner.open(f"{first}.py", "w") as source:
                                emit(source, first, min(BLOCK, start + width - first))
        audit(Path(tmp.name), width, start=start)
        os.replace(tmp.name, directory / name)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return start


def generate(tasks, workers):
    if workers < 1:
        raise ValueError("Expected a positive worker count")
    if workers == 1:
        yield from map(write_module, tasks)
        return
    tasks = iter(tasks)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = set()
        while True:
            while len(pending) < 2 * workers:
                task = next(tasks, None)
                if task is None:
                    break
                pending.add(pool.submit(write_module, task))
            if not pending:
                break
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                yield future.result()


def extend_tail(path, old_width, width):
    """Replace the verified partial final file only after its full version passes."""
    start = int(path.stem)
    audit(path, old_width)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        publish_archive(start, width, Path(tmp), _write_source, True)
        os.replace(Path(tmp) / path.name, path)
