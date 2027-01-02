"""Read the nested ZIP inside a ZIP without importing Python code."""
import io
from functools import lru_cache
from .errors import ArchiveError, MissingEntryError
import zipfile
from contextlib import contextmanager

MAX_INNER = 32 * 1024 * 1024
MAX_OUTER = MAX_INNER + 65536
MAX_SOURCE = 320 * 1024 * 1024
HEADER = b"def is_even(number: int) -> bool:\n"


def _member(archive, name, limit):
    entries = archive.infolist()
    if len(entries) != 1 or entries[0].filename != name or entries[0].file_size > limit:
        raise ArchiveError(f"Invalid archive member: {name}")
    return entries[0]


@contextmanager
def inner_zip(stream, start):
    stream.seek(0, io.SEEK_END)
    if stream.tell() > MAX_OUTER:
        raise ArchiveError("Oversized outer archive")
    stream.seek(0)
    with zipfile.ZipFile(stream) as outer:
        data = outer.read(_member(outer, f"{start}.zip", MAX_INNER))
    with zipfile.ZipFile(io.BytesIO(data)) as inner:
        if inner.comment in SEGMENTED:
            entries = inner.infolist()
            if not 1 <= len(entries) <= (500 if inner.comment == V4 else 100) or sum(e.file_size for e in entries) > MAX_SOURCE:
                raise ArchiveError("Invalid segmented archive size")
            for i, entry in enumerate(entries):
                if entry.filename != f"{start + i * BLOCK}.py":
                    raise ArchiveError("Invalid segmented member order")
        else:
            _member(inner, f"{start}.py", MAX_SOURCE)
        yield inner


V2 = b"parity-v2"
V4 = b"parity-v4"
SEGMENTED = (V2, V4)
BLOCK = 10_000


def member_start(inner, start, n):
    if inner.comment not in SEGMENTED:
        return start
    index = (n - start) // BLOCK
    if not 0 <= index < len(inner.infolist()):
        raise MissingEntryError(f"Missing segmented block for {n}")
    return start + index * BLOCK


def _line(lines):
    line = lines.readline(257)
    if len(line) > 256:
        raise ArchiveError("Oversized source line")
    return line.strip() if line else None


CHUNK = 512 * 1024


def blocks(lines):
    while True:
        data = lines.read(CHUNK)
        if not data:
            return
        if not data.endswith(b"\n"):
            data += lines.readline(257)
        yield data


def search(lines, number):
    prefix = f"if number == {number}: return ".encode("ascii")
    for data in blocks(lines):
        pos = data.find(prefix)
        while pos >= 0:
            left = data.rfind(b"\n", 0, pos) + 1
            right = data.find(b"\n", pos)
            if right == -1:
                right = len(data)
            if right - left > 256:
                raise ArchiveError("Oversized source line")
            line = data[left:right].strip()
            if line in (prefix + b"True", prefix + b"False"):
                result = line.endswith(b"True")
                if result != (number % 2 == 0):
                    raise ArchiveError(f"Incorrect parity entry for {number}")
                return result
            pos = data.find(prefix, pos + len(prefix))
    raise MissingEntryError(f"Missing parity entry for {number}")


def lookup(stream, start: int, number: int) -> bool:
    with inner_zip(stream, start) as inner:
        first = member_start(inner, start, number)
        with inner.open(f"{first}.py") as lines:
            return search(lines, number)


def audit(path, width, *, start=None):
    """Check all entries in order and read to EOF for ZIP checksum validation."""
    if start is None:
        start = int(path.stem)
    with path.open("rb") as stream, inner_zip(stream, start) as inner:
        stride = BLOCK if inner.comment in SEGMENTED else width
        if len(inner.infolist()) != (width + stride - 1) // stride:
            raise ArchiveError("Incomplete block list")
        for first in range(start, start + width, stride):
            with inner.open(f"{first}.py") as lines:
                _audit_lines(lines, path, first, min(stride, start + width - first))


def _audit_lines(lines, path, start, width):
    if width == BLOCK and start >= BLOCK and start % BLOCK == 0:
        expected = _template().replace(b"@", str(start // BLOCK).encode("ascii"))
        data = lines.read(len(expected) + 1)
        if data == expected:
            return
        # Older archives can differ in whitespace. Preserve strict semantic checks.
        _audit_individual(io.BytesIO(data + lines.read()), path, start, width)
        return
    _audit_individual(lines, path, start, width)


@lru_cache(maxsize=1)
def _template():
    # An aligned block shares its decimal prefix. BLOCK is even and equals 10**4.
    return HEADER + b"".join(
        b"    if number == @%04d: return %s\n" % (i, b"False" if i & 1 else b"True")
        for i in range(BLOCK)
    )


def _audit_individual(lines, path, start, width):
    if _line(lines) != HEADER.strip():
        raise ArchiveError(f"Unexpected header in {path}")
    for n in range(start, start + width):
        expected = f"if number == {n}: return {n % 2 == 0}".encode("ascii")
        if _line(lines) != expected:
            raise ArchiveError(f"Invalid entry {n} in {path}")
    if lines.read(257).strip() or lines.read(1):
        raise ArchiveError(f"Unexpected trailing data in {path}")


def search_many(lines, numbers):
    pending = set(numbers)
    if len(pending) == 1:
        number = pending.pop()
        return {number: search(lines, number)}
    found = {}
    for data in blocks(lines):
        for line in data.splitlines():
            if len(line) > 256:
                raise ArchiveError("Oversized source line")
            line = line.strip()
            if not line.startswith(b"if number == "):
                continue
            field, sep, literal = line[13:].partition(b": return ")
            if not sep or not field.isdigit() or literal not in (b"True", b"False"):
                continue
            n = int(field)
            if n not in pending or field != str(n).encode():
                continue
            if (literal == b"True") != (n % 2 == 0):
                raise ArchiveError(f"Incorrect parity entry for {n}")
            found[n] = literal == b"True"
            pending.remove(n)
            if not pending:
                return found
    raise MissingEntryError(f"Missing entries: {len(pending)}")


def lookup_many(stream, start, numbers):
    with inner_zip(stream, start) as inner:
        groups, found = {}, {}
        for n in numbers:
            groups.setdefault(member_start(inner, start, n), set()).add(n)
        for first, group in groups.items():
            with inner.open(f"{first}.py") as lines:
                found.update(search_many(lines, group))
        return found
