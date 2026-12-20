import io
import zipfile
from pathlib import Path

from .config_generator import step, files_x_folder

BASE = Path(__file__).resolve().parent / "number_modules"
MAX_INNER = 16 * 1024 * 1024
MAX_SOURCE = 128 * 1024 * 1024


def _member(archive, name, limit):
    entries = archive.infolist()
    if len(entries) != 1 or entries[0].filename != name or entries[0].file_size > limit:
        raise ValueError(f"Invalid archive member: {name}")
    return entries[0]


def _lookup(path, start, number):
    """Treat generated Python as data. Never import or extract archive contents."""
    if path.stat().st_size > MAX_INNER + 65536:
        raise ValueError("Oversized outer archive")
    with zipfile.ZipFile(path) as outer:
        data = outer.read(_member(outer, path.name, MAX_INNER))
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


def is_even(number: int) -> bool:
    if not isinstance(number, int):
        raise TypeError("Please enter an integer!")
    index = number // step
    start = index * step
    path = BASE / str(index // files_x_folder) / f"{start}.zip"
    try:
        return _lookup(path, start, number)
    except Exception as exc:
        # Preserve the existing public error format for callers.
        return f"Error: {exc}"
