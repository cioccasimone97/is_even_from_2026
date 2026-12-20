"""Bounded generation with atomic publication of each completed archive."""
import os
import tempfile
import zipfile
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from .archive import HEADER, audit, V2, BLOCK


PROFILES = {
    "default": (zipfile.ZIP_DEFLATED, 6, zipfile.ZIP_DEFLATED),
    "fast": (zipfile.ZIP_DEFLATED, 1, zipfile.ZIP_DEFLATED),
    "dense": (zipfile.ZIP_DEFLATED, 9, zipfile.ZIP_DEFLATED),
    "stored-outer": (zipfile.ZIP_DEFLATED, 6, zipfile.ZIP_STORED),
    "lzma": (zipfile.ZIP_LZMA, None, zipfile.ZIP_DEFLATED),
}


def _write_source(source, start, width):
    source.write(HEADER)
    end = start + width
    for first in range(start, end, 4096):
        chunk = b"".join(
            b"    if number == %d: return %s\n" % (i, b"False" if i & 1 else b"True")
            for i in range(first, min(first + 4096, end))
        )
        source.write(chunk)


def write_module(task):
    """Stream both compression layers and publish only a completed archive."""
    start, width, directory, *options = task
    version = options[0] if options else 1
    profile = options[1] if len(options) > 1 else "default"
    codec, level, outer_codec = PROFILES[profile]
    if version not in (1, 2):
        raise ValueError("Unsupported archive format")
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{start}.zip"
    target = directory / name
    if target.exists() and target.stat().st_size:
        raise FileExistsError(target)
    tmp = tempfile.NamedTemporaryFile(dir=directory, prefix="parity-", suffix=".part", delete=False)
    try:
        with tmp, zipfile.ZipFile(tmp, "w", outer_codec, compresslevel=9) as outer:
            with outer.open(name, "w") as stream:
                with zipfile.ZipFile(stream, "w", codec, compresslevel=level) as inner:
                    stride = width
                    if version == 2:
                        inner.comment = V2
                        stride = BLOCK
                    for first in range(start, start + width, stride):
                        with inner.open(f"{first}.py", "w") as source:
                            _write_source(source, first, min(stride, start + width - first))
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
