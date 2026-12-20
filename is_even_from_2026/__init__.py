"""Public interface for archive-backed parity checks."""
import io
import time
from .cache import cache_info, cached, clear_cache, configure_cache
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from .errors import ArchiveError, MissingEntryError
from .archive import MAX_OUTER, lookup, lookup_many
from .layout import DEFAULT, locations

__all__ = ["ArchiveError", "MissingEntryError", "is_even", "is_even_many", "locations", "cache_info", "clear_cache", "configure_cache"]
REMOTE = ("https://raw.githubusercontent.com/cioccasimone97/"
          "is_even_from_2026/main/is_even_from_2026/number_modules")


def is_even(number: int, *, fetch: bool = False) -> bool:
    """Use the absolute value. Only fetch missing archives when explicitly enabled."""
    if isinstance(number, bool) or not isinstance(number, int):
        raise TypeError("Please enter an integer!")
    number = abs(int(number))
    index = number // DEFAULT.width
    start = index * DEFAULT.width
    path = DEFAULT.resolve(index)
    key, load = _archive(path, fetch)

    def read():
        return lookup(io.BytesIO(cached(key, load)), start, number)

    return cached((key, number), read)


def _archive(path, fetch):
    try:
        stat = path.stat()
    except FileNotFoundError:
        if not fetch:
            raise
        url = f"{REMOTE}/{path.parent.name}/{path.name}"

        def download():
            for attempt in range(3):
                try:
                    with urlopen(url, timeout=15) as response:
                        return response.read(MAX_OUTER + 1)
                except HTTPError as exc:
                    if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                        raise
                    exc.close()
                except (URLError, TimeoutError, ConnectionError):
                    if attempt == 2:
                        raise
                time.sleep(2 ** attempt)

        return (path, url, int(time.monotonic() // 300)), download

    def local():
        with path.open("rb") as stream:
            return stream.read(MAX_OUTER + 1)

    return (path, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns), local


def is_even_many(numbers, *, fetch=False):
    """Read each requested archive once, even for repeated and signed inputs."""
    order, groups, results = [], {}, {}
    for value in numbers:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("Please enter integers!")
        n = abs(int(value))
        order.append(n)
        groups.setdefault(n // DEFAULT.width, set()).add(n)
    for index, group in groups.items():
        key, load = _archive(DEFAULT.resolve(index), fetch)
        data = io.BytesIO(cached(key, load))
        results.update(lookup_many(data, index * DEFAULT.width, group))
    return [results[n] for n in order]
