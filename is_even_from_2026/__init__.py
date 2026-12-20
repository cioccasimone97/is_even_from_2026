"""Public interface for archive-backed parity checks."""
import io
from urllib.request import urlopen

from .archive import MAX_OUTER, lookup
from .layout import DEFAULT, locations

__all__ = ["is_even", "locations"]
REMOTE = ("https://raw.githubusercontent.com/cioccasimone97/"
          "is_even_from_2026/main/is_even_from_2026/number_modules")


def is_even(number: int, *, fetch: bool = False) -> bool:
    """Use the absolute value. Only fetch missing archives when explicitly enabled."""
    if not isinstance(number, int):
        raise TypeError("Please enter an integer!")
    number = abs(int(number))
    index = number // DEFAULT.width
    start = index * DEFAULT.width
    path = DEFAULT.resolve(index)
    try:
        stream = path.open("rb")
    except FileNotFoundError:
        if not fetch:
            raise
        url = f"{REMOTE}/{path.parent.name}/{path.name}"
        with urlopen(url, timeout=15) as response:
            stream = io.BytesIO(response.read(MAX_OUTER + 1))
    with stream:
        return lookup(stream, start, number)
