"""On-disk inventory shared by generation and manual maintenance."""
import os
import zipfile
import zlib
from .archive import audit
import json
import sqlite3
from contextlib import closing
import subprocess
from dataclasses import dataclass, field

from .layout import DEFAULT, Layout


def check_checkout():
    root = DEFAULT.root.parent.parent
    if (root / ".git").exists():
        setting = subprocess.run(
            ["git", "config", "--bool", "--get", "core.sparseCheckout"],
            cwd=root, capture_output=True, text=True,
        )
        if setting.returncode not in (0, 1) or setting.stdout.strip() == "true":
            raise RuntimeError("Inventory requires a full checkout")


def _indices(directory, layout, db):
    stamp = f"{layout.width}:{directory.stat().st_mtime_ns}"
    if db is not None:
        row = db.execute("SELECT blocks FROM folders WHERE name=? AND stamp=?",
                         (directory.name, stamp)).fetchone()
        if row:
            return json.loads(row[0])
    blocks = []
    with os.scandir(directory) as entries:
        for entry in entries:
            if not entry.name.endswith(".zip") or not entry.is_file():
                continue
            stem = entry.name[:-4]
            if not stem.isdecimal():
                raise ValueError(f"Invalid archive name: {entry.path}")
            index, remainder = divmod(int(stem), layout.width)
            if remainder or str(int(stem)) != stem:
                raise ValueError(f"Misaligned archive: {entry.path}")
            if not entry.stat().st_size:
                continue
            blocks.append(index)
    if db is not None and stamp == f"{layout.width}:{directory.stat().st_mtime_ns}":
        db.execute("INSERT OR REPLACE INTO folders VALUES (?,?,?)",
                   (directory.name, stamp, json.dumps(blocks)))
    return blocks


@dataclass
class Inventory:
    layout: Layout
    folders: dict = field(default_factory=dict)
    duplicates: int = 0

    @classmethod
    def scan(cls, layout=DEFAULT, *, indexed=False):
        if not indexed or not layout.root.exists():
            return cls._scan(layout, None)
        with closing(sqlite3.connect(str(layout.root / ".inventory.sqlite"))) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS folders "
                       "(name TEXT PRIMARY KEY, stamp TEXT, blocks TEXT)")
            return cls._scan(layout, db)

    @classmethod
    def _scan(cls, layout, db):
        result = cls(layout)
        if not layout.root.exists():
            return result
        for directory in sorted(layout.root.iterdir()):
            if not directory.name.isdecimal() or not directory.is_dir():
                continue
            for index in _indices(directory, layout, db):
                if index in result.folders:
                    result.duplicates += 1
                    if directory.name != str(index // layout.per_folder):
                        continue
                result.folders[index] = directory.name
        return result

    def invalid(self):
        """Check each selected archive without changing or removing any file."""
        for index in sorted(self.folders):
            path = self.path(index)
            try:
                audit(path, self.layout.width)
            except (ValueError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as exc:
                yield path, str(exc)

    @property
    def holes(self):
        return max(self.folders, default=-1) + 1 - len(self.folders)

    def alternate_locations(self):
        return {i: folder for i, folder in self.folders.items()
                if folder != str(i // self.layout.per_folder)}

    def path(self, index):
        return self.layout.root / self.folders[index] / self.layout.canonical(index).name

    def missing(self, count):
        index = 0
        while count > 0:
            if index not in self.folders:
                path = self.layout.canonical(index)
                yield int(path.stem), self.layout.width, path.parent
                count -= 1
            index += 1
