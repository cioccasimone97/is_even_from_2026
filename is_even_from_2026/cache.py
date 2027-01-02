"""Bounded least recently used cache with per-key in-flight coordination."""
from collections import OrderedDict, namedtuple
from concurrent.futures import Future
from threading import RLock

Info = namedtuple("Info", "hits misses entries payload_bytes max_bytes")


class Cache:
    def __init__(self, limit=32 * 1024**2):
        self.lock = RLock()
        self.configure(limit)

    def configure(self, limit):
        if not isinstance(limit, int) or limit < 0:
            raise ValueError("Expected a nonnegative byte count")
        with self.lock:
            self.limit = limit
            self.clear()

    def clear(self):
        with self.lock:
            self.items = OrderedDict()
            self.loading = {}
            self.used = self.hits = self.misses = 0

    def info(self):
        with self.lock:
            return Info(self.hits, self.misses, len(self.items), self.used, self.limit)

    def get(self, key):
        with self.lock:
            if key in self.items:
                self.hits += 1
                self.items.move_to_end(key)
                return self.items[key][0]
            return None

    def cached(self, key, load):
        with self.lock:
            if key in self.items:
                self.hits += 1
                self.items.move_to_end(key)
                return self.items[key][0]
            self.misses += 1
            pending = self.loading
            owner = key not in pending
            if owner:
                pending[key] = Future()
            future = pending[key]
        if not owner:
            return future.result()
        try:
            value = load()
            payload = value[1] if isinstance(value, tuple) else value
            cost = len(payload) if isinstance(payload, bytes) else 1
            with self.lock:
                if pending is self.loading and self.limit and cost <= self.limit:
                    while self.items and (self.used + cost > self.limit or len(self.items) >= 4096):
                        self.used -= self.items.popitem(last=False)[1][1]
                    self.items[key] = value, cost
                    self.used += cost
            future.set_result(value)
            return value
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                pending.pop(key)


shared = Cache()
cached = shared.cached
configure_cache = shared.configure
clear_cache = shared.clear
cache_info = shared.info
