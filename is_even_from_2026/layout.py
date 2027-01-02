"""Translate a nonnegative archive index into a physical ZIP path."""
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config_generator import files_x_folder, step

MANIFEST = Path(__file__).with_name("locations.json")


@lru_cache(maxsize=1)
def locations():
    data = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    if "ranges" not in data:
        return data
    return {str(i): folder for start, end, folder in data["ranges"]
            for i in range(start, end + 1)}


def compact(mapping):
    ranges = []
    for index, folder in sorted(mapping.items()):
        if ranges and ranges[-1][1] + 1 == index and ranges[-1][2] == folder:
            ranges[-1][1] = index
        else:
            ranges.append([index, index, folder])
    return {"ranges": ranges}


@dataclass(frozen=True)
class Layout:
    root: Path = Path(__file__).resolve().parent / "number_modules"
    width: int = step
    per_folder: int = files_x_folder

    def __post_init__(self):
        if self.width <= 0 or self.per_folder <= 0:
            raise ValueError("Block and folder sizes must be positive")

    def canonical(self, index: int) -> Path:
        if index < 0:
            raise ValueError("Negative archive index")
        return self.root / str(index // self.per_folder) / f"{index * self.width}.zip"

    def resolve(self, index: int) -> Path:
        path = self.canonical(index)
        if path.exists():
            return path
        folder = locations().get(str(index))
        if isinstance(folder, str) and folder.isdecimal():
            return self.root / folder / path.name
        return path


DEFAULT = Layout()


def balanced(legacy=DEFAULT):
    """Keep the original folder boundaries with five times the archive width."""
    if legacy.per_folder % 5:
        raise ValueError("Expected a folder size divisible by five")
    root = legacy.root if (legacy.root / FINAL).is_file() else legacy.root / "v4"
    return Layout(root, legacy.width * 5, legacy.per_folder // 5)


FINAL = "layout-v4.json"
PENDING = "layout-v4.pending"
V4_LAYOUT = balanced()
