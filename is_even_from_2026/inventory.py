"""On-disk inventory shared by generation and manual maintenance."""
import os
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


@dataclass
class Inventory:
    layout: Layout
    folders: dict = field(default_factory=dict)
    duplicates: int = 0

    @classmethod
    def scan(cls, layout=DEFAULT):
        result = cls(layout)
        if not layout.root.exists():
            return result
        for directory in sorted(layout.root.iterdir()):
            if not directory.name.isdecimal() or not directory.is_dir():
                continue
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
                    if index in result.folders:
                        result.duplicates += 1
                        if directory.name != str(index // layout.per_folder):
                            continue
                    result.folders[index] = directory.name
        return result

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
