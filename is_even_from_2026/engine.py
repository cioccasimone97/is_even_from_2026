"""Archive selection and grouped reads across both generations."""
import io
import time
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from .archive import MAX_OUTER, inner_zip, lookup, lookup_many
from .cache import Cache
from .layout import DEFAULT, balanced, FINAL, PENDING

REMOTE = ("https://raw.githubusercontent.com/cioccasimone97/"
          "is_even_from_2026/main/is_even_from_2026/number_modules")


def normalize(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("Please enter an integer!")
    return abs(int(value))


class ParityEngine:
    def __init__(self, *, layout=DEFAULT, fetch=False, cache_size=32 * 1024**2,
                 timeout=15, retries=3, opener=urlopen, cache=None, cache_dir=None, workers=4):
        if workers < 1 or retries < 1 or timeout <= 0:
            raise ValueError("Expected positive timeout and attempts")
        self.workers = workers
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.layout = layout
        self.v4 = balanced(layout) if layout.per_folder % 5 == 0 else None
        self.fetch = fetch
        self.cache = cache if cache is not None else Cache(cache_size)
        self.timeout, self.retries, self.opener = timeout, retries, opener

    def cache_info(self):
        return self.cache.info()

    def clear_cache(self):
        self.cache.clear()

    def _download(self, path):
        if self.cache_dir is None:
            return self._request(path)
        dest = self.cache_dir / path.relative_to(self.layout.root)
        if dest.exists() and time.time() - dest.stat().st_mtime < 300:
            with dest.open("rb") as stream:
                return stream.read(MAX_OUTER + 1)
        data = self._request(path)
        with inner_zip(io.BytesIO(data), int(path.stem)):
            pass
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
            f.write(data)
        try:
            os.replace(f.name, dest)
        finally:
            Path(f.name).unlink(missing_ok=True)
        return data

    def _request(self, path):
        url = f"{REMOTE}/{path.relative_to(self.layout.root).as_posix()}"
        for attempt in range(self.retries):
            try:
                with self.opener(url, timeout=self.timeout) as response:
                    return response.read(MAX_OUTER + 1)
            except HTTPError as exc:
                if exc.code not in (408, 429, 500, 502, 503, 504) or attempt + 1 == self.retries:
                    raise
                exc.close()
            except (URLError, TimeoutError, ConnectionError):
                if attempt + 1 == self.retries:
                    raise
            time.sleep(2 ** attempt)

    def _source(self, n):
        index = n // self.layout.width
        modern = self.v4.canonical(index // 5) if self.v4 else None
        flat = self.layout.canonical(index - index % 5) if modern else None
        if modern and modern.is_file():
            path = modern
        elif flat and ((self.layout.root / FINAL).exists() or
                       ((self.layout.root / PENDING).exists() and flat.is_file())):
            path = flat
        else:
            path = self.layout.resolve(index)
        try:
            stat = path.stat()
        except FileNotFoundError:
            if not self.fetch:
                raise
            epoch = int(time.monotonic() // 300)

            def remote():
                candidates = list(dict.fromkeys(p for p in (path, modern, flat) if p))
                for candidate in candidates:
                    try:
                        if candidate == path:
                            data = self._download(candidate)
                        else:
                            data = self.cache.cached(("remote-v4", candidate, epoch),
                                                     lambda: self._download(candidate))
                        return int(candidate.stem), data
                    except HTTPError as exc:
                        if exc.code != 404 or candidate == candidates[-1]:
                            raise
                        exc.close()
            key = (path, epoch)
            return key, remote

        def local():
            with path.open("rb") as stream:
                return int(path.stem), stream.read(MAX_OUTER + 1)
        return (path, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns), local

    def is_even(self, number):
        n = normalize(number)
        key, load = self._source(n)

        def read():
            start, data = self.cache.cached(key, load)
            return lookup(io.BytesIO(data), start, n)
        return self.cache.cached((key, n), read)

    def is_odd(self, number):
        return not self.is_even(number)

    def is_even_many(self, numbers):
        order = [normalize(n) for n in numbers]
        groups, sources, result = {}, {}, {}
        for n in set(order):
            index = n // self.layout.width
            if index not in sources:
                sources[index] = self._source(n)
            key, load = sources[index]
            hit = self.cache.get((key, n))
            if hit is None:
                groups.setdefault(key, (load, set()))[1].add(n)
            else:
                result[n] = hit

        def read(item):
            key, (load, group) = item
            start, data = self.cache.cached(key, load)
            values = lookup_many(io.BytesIO(data), start, group)
            for n, value in values.items():
                self.cache.cached((key, n), lambda: value)
            return values

        if self.fetch and len(groups) > 1 and self.workers > 1:
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                for values in pool.map(read, groups.items()):
                    result.update(values)
        else:
            for item in groups.items():
                result.update(read(item))
        return [result[n] for n in order]
