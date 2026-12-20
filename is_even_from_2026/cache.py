"""Shared LRU. The byte limit covers payloads, with a separate metadata cap."""
from collections import OrderedDict, namedtuple
from threading import RLock

Info = namedtuple("Info", "hits misses entries payload_bytes max_bytes")
_lock = RLock()
_items = OrderedDict()
_limit = 32 * 1024 * 1024
_used = _hits = _misses = 0


def clear_cache():
    global _used, _hits, _misses
    with _lock:
        _items.clear()
        _used = _hits = _misses = 0


def configure_cache(max_bytes):
    global _limit
    if not isinstance(max_bytes, int) or max_bytes < 0:
        raise ValueError("Expected a nonnegative byte count")
    with _lock:
        _limit = max_bytes
        clear_cache()


def cache_info():
    with _lock:
        return Info(_hits, _misses, len(_items), _used, _limit)


def cached(key, load):
    global _used, _hits, _misses
    with _lock:
        if key in _items:
            _hits += 1
            _items.move_to_end(key)
            return _items[key][0]
        _misses += 1
    value = load()
    cost = len(value) if isinstance(value, bytes) else 1
    with _lock:
        if key not in _items and cost <= _limit and _limit:
            while _items and (_used + cost > _limit or len(_items) >= 4096):
                _used -= _items.popitem(last=False)[1][1]
            _items[key] = value, cost
            _used += cost
    return value
