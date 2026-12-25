import threading
import time


class RateLimiter:
    """Fixed-window request counter per client (per process). Memory is bounded by ``max_clients``."""

    def __init__(self, limit: int, window_seconds: float = 60.0, max_clients: int = 10_000, clock=time.monotonic):
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_clients = max_clients
        self._clock = clock
        self._lock = threading.Lock()
        self._window_start = clock()
        self._counts: dict[str, int] = {}

    def allow(self, client: str) -> bool:
        with self._lock:
            now = self._clock()
            if now - self._window_start >= self.window_seconds:
                self._window_start = now
                self._counts.clear()
            count = self._counts.get(client, 0)
            if count >= self.limit or (count == 0 and len(self._counts) >= self.max_clients):
                return False
            self._counts[client] = count + 1
            return True
