import threading
import time
from collections import OrderedDict
from typing import Any, Optional, Tuple

from .base import CacheInterface
from .metrics import CacheMetrics


class InMemoryCache(CacheInterface):
    """Per-process LRU cache with TTL. Bounded: prefixes come from unauthenticated clients."""

    def __init__(self, max_entries: int = 50_000):
        self.max_entries = max_entries
        self._store: "OrderedDict[str, Tuple[Any, float]]" = OrderedDict()  # key -> (value, expire_at)
        self._lock = threading.Lock()

    def is_available(self) -> bool:
        return bool(self._store)

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            value, expire_at = self._store.get(key, (None, 0.0))
            hit = expire_at > time.monotonic()
            if hit:
                self._store.move_to_end(key)
            else:
                self._store.pop(key, None)
        if hit:
            CacheMetrics.record_hit()
            return value
        CacheMetrics.record_miss()
        return None

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        with self._lock:
            self._store[key] = (value, time.monotonic() + ttl_seconds)
            self._store.move_to_end(key)
            if len(self._store) > self.max_entries:
                self._store.popitem(last=False)
        CacheMetrics.record_set()

    def delete(self, key: str) -> None:
        with self._lock:
            deleted = self._store.pop(key, None) is not None
        if deleted:
            CacheMetrics.record_delete()

    def get_ttl(self, key: str) -> int:
        with self._lock:
            entry = self._store.get(key)
        remaining = entry[1] - time.monotonic() if entry else 0.0
        return int(remaining) if remaining > 0 else -2  # -2: key not found, as in Redis
