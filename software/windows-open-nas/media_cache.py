"""Small process-local cache for repeat image previews in the Windows client.

Media bytes never touch disk. Callers provide an opaque connection epoch so
entries cannot be reused after reconnecting as another NAS/account.
"""
from collections import OrderedDict
import threading


class PreviewCache:
    """Thread-safe byte-bounded LRU; deliberately limited to small previews."""

    def __init__(self, max_bytes=16 * 1024 * 1024, max_item_bytes=8 * 1024 * 1024):
        self.max_bytes = max(0, int(max_bytes))
        self.max_item_bytes = max(0, min(int(max_item_bytes), self.max_bytes))
        self._items = OrderedDict()
        self._size = 0
        self.hits = 0
        self.misses = 0
        self._lock = threading.RLock()

    @property
    def byte_count(self):
        with self._lock:
            return self._size

    def get(self, key):
        with self._lock:
            value = self._items.pop(key, None)
            if value is None:
                self.misses += 1
                return None
            self._items[key] = value
            self.hits += 1
            return value

    def put(self, key, data):
        data = bytes(data)
        if not data or len(data) > self.max_item_bytes or not self.max_bytes:
            return False
        with self._lock:
            previous = self._items.pop(key, None)
            if previous is not None:
                self._size -= len(previous)
            while self._items and self._size + len(data) > self.max_bytes:
                _, removed = self._items.popitem(last=False)
                self._size -= len(removed)
            if len(data) > self.max_bytes:
                return False
            self._items[key] = data
            self._size += len(data)
            return True

    def invalidate_path(self, scope, share, path):
        """Invalidate a path and descendants (directories can be renamed/deleted)."""
        target = str(path).replace('/', '\\').strip('\\').casefold()
        prefix = target + '\\'
        with self._lock:
            for key in tuple(self._items):
                if len(key) < 5 or key[0] != scope or key[1] != share:
                    continue
                cached_path = key[2]
                if cached_path == target or cached_path.startswith(prefix):
                    self._size -= len(self._items.pop(key))

    def clear(self):
        with self._lock:
            self._items.clear()
            self._size = 0
