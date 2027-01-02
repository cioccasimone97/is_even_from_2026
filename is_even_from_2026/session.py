"""Durable generation plans and rotating verification of existing archives."""
import json
import os
import shutil
import tempfile
import zipfile
import zlib
import lzma
from pathlib import Path

from .archive import audit
from .writer import write_module


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def plan(catalog, count, gaps_only, checkpoint, dry_run):
    """Reuse the original end of an interrupted run with the same options."""
    stop = None
    if checkpoint.is_file():
        state = json.loads(checkpoint.read_text())
        if state["options"] == [count, gaps_only]:
            stop = state["stop"]
    tasks = []
    for task in catalog.tasks(count, gaps_only):
        if stop is not None and task[0] >= stop:
            break
        tasks.append(task)
    if tasks and not dry_run and stop is None:
        start, width, _ = tasks[-1]
        save(checkpoint, {"options": [count, gaps_only], "stop": start + width})
    return tasks


def repair(path, width, backup, *, v4=False):
    """Keep the original until the replacement has passed a full audit."""
    if backup.exists() or path.is_symlink():
        raise FileExistsError(backup)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        write_module((int(path.stem), width, Path(tmp)), v4=v4)
        backup.parent.mkdir(parents=True, exist_ok=True)
        with backup.open("xb") as out, path.open("rb") as src:
            shutil.copyfileobj(src, out)
        os.replace(Path(tmp) / path.name, path)


def verify_next(catalog, state):
    cursor = state / "audit.json"
    first = json.loads(cursor.read_text()) if cursor.exists() else 0
    selected = next(((p, w) for p, w in catalog.archives() if int(p.stem) >= first), None)
    if selected is None:
        selected = next(catalog.archives(), None)
    if selected is None:
        return
    path, width = selected
    try:
        audit(path, width)
    except (ValueError, zipfile.BadZipFile, EOFError, zlib.error, lzma.LZMAError):
        backup = state / "damaged" / path.relative_to(catalog.old.layout.root)
        repair(path, width, backup, v4=path.parent.parent == catalog.new.layout.root)
        print(f"Repaired {path}. Original retained in {backup}")
    save(cursor, int(path.stem) + width)
