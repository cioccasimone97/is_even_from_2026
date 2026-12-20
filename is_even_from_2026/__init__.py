import io
import json
from functools import lru_cache
import zipfile
from urllib.request import urlopen
from pathlib import Path

from .config_generator import step, files_x_folder

BASE = Path(__file__).resolve().parent / "number_modules"
MAX_INNER = 16 * 1024 * 1024
MAX_SOURCE = 128 * 1024 * 1024


@lru_cache(maxsize=1)
def locations():
    path = Path(__file__).with_name("locations.json")
    return json.loads(path.read_text()) if path.exists() else {}


def _member(archive, name, limit):
    entries = archive.infolist()
    if len(entries) != 1 or entries[0].filename != name or entries[0].file_size > limit:
        raise ValueError(f"Invalid archive member: {name}")
    return entries[0]


def _lookup(path, start, number):
    """Treat generated Python as data. Never import or extract archive contents."""
    return _read(path, path.name, path.stat().st_size, number)


def _read(path, name, size, number):
    start = int(name[:-4])
    if size > MAX_INNER + 65536:
        raise ValueError("Oversized outer archive")
    with zipfile.ZipFile(path) as outer:
        data = outer.read(_member(outer, name, MAX_INNER))
    with zipfile.ZipFile(io.BytesIO(data)) as inner:
        member = _member(inner, f"{start}.py", MAX_SOURCE)
        with inner.open(member) as source:
            prefix = f"if number == {int(number)}: return ".encode("ascii")
            while True:
                line = source.readline(257)
                if not line:
                    raise ValueError("Missing parity entry")
                if len(line) > 256:
                    raise ValueError("Oversized source line")
                line = line.strip()
                if line == prefix + b"True":
                    return True
                if line == prefix + b"False":
                    return False


def is_even(number: int, *, fetch: bool = False) -> bool:
    """Read the local archive or, if requested, stream a missing ZIP from GitHub."""
    if not isinstance(number, int):
        raise TypeError("Please enter an integer!")
    number = abs(int(number))
    index = number // step
    start = index * step
    folder = index // files_x_folder
    path = BASE / str(folder) / f"{start}.zip"
    alternate = locations().get(str(index))
    if alternate and alternate.isdigit() and not path.exists():
        folder = alternate
        path = BASE / folder / path.name
    if not fetch or path.exists():
        return _lookup(path, start, number)
    url = ("https://raw.githubusercontent.com/cioccasimone97/is_even_from_2026/"
           f"main/is_even_from_2026/number_modules/{folder}/{path.name}")
    with urlopen(url, timeout=15) as response:
        data = response.read(MAX_INNER + 65537)
    return _read(io.BytesIO(data), path.name, len(data), number)
