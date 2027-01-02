"""Public interface for archive-backed parity checks."""
from urllib.request import urlopen

from .cache import cache_info, clear_cache, configure_cache, shared
from .engine import ParityEngine
from .errors import ArchiveError, MissingEntryError
from .layout import DEFAULT, locations

__all__ = ["ArchiveError", "MissingEntryError", "ParityEngine", "is_even", "is_odd",
           "is_even_many", "locations", "cache_info", "clear_cache", "configure_cache"]


def _engine(fetch):
    return ParityEngine(layout=DEFAULT, fetch=fetch, opener=urlopen, cache=shared)


def is_even(number: int, *, fetch: bool = False) -> bool:
    return _engine(fetch).is_even(number)


def is_odd(number: int, *, fetch: bool = False) -> bool:
    return _engine(fetch).is_odd(number)


def is_even_many(numbers, *, fetch=False):
    return _engine(fetch).is_even_many(numbers)
