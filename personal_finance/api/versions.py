"""An LRU of built dashboard versions, shared by the sync endpoints."""
import threading
import time
from collections import OrderedDict
from uuid import UUID

from personal_finance.books.repository import BookRepository, UpdateRow, VersionNotFound
from personal_finance.books.version import LoadedVersion, build_version


# A version built while exchange rates couldn't be downloaded is built again after this long.
_RETRY_SECONDS = 600


class VersionCache:
    """Versions are built at most once at a time, without holding up the others: a build can
    wait on downloads."""

    def __init__(self, repo: BookRepository, size: int = 8):
        self._repo = repo
        self._size = size
        self._entries: OrderedDict[tuple[UUID, int], LoadedVersion] = OrderedDict()
        self._lock = threading.Lock()  # guards the dicts below; never held while building
        self._building: dict[tuple[UUID, int], threading.Lock] = {}
        # When each version built with a failed exchange rate download was built.
        self._failed_at: dict[tuple[UUID, int], float] = {}

    def get(self, book_id: UUID, seq: int) -> LoadedVersion:
        # Always ask the database, even on a hit: an undone version is never served.
        update = self._repo.get_update(book_id, seq)
        if update.undone:
            raise VersionNotFound(f"Version {seq} was undone")
        key = (book_id, seq)
        with self._lock:
            if (version := self._cached(key)) is not None:
                return version
            building = self._building.setdefault(key, threading.Lock())
        with building:
            with self._lock:
                if (version := self._cached(key)) is not None:  # built while this request waited
                    return version
            try:
                content = self._repo.load_content(book_id, seq)
                if not content.accounts:
                    raise VersionNotFound("This version has no accounts.")
                version = build_version(content, update.as_of, book_id, seq)
                with self._lock:
                    self._store(key, version)
            finally:
                with self._lock:
                    self._building.pop(key, None)
            return version

    def put(self, version: LoadedVersion, book_id: UUID, update: UpdateRow) -> None:
        """Keep the version built to check ``update`` before it was saved, so it isn't built again."""
        version.mark_saved(book_id, update.seq, update.as_of)
        with self._lock:
            self._store((book_id, update.seq), version)

    def forget(self, book_id: UUID) -> None:
        with self._lock:
            for key in [k for k in self._entries if k[0] == book_id]:
                del self._entries[key]
                self._failed_at.pop(key, None)

    def _cached(self, key: tuple[UUID, int]) -> LoadedVersion | None:
        if key not in self._entries or self._retry_rates(key):
            return None
        self._entries.move_to_end(key)
        return self._entries[key]

    def _store(self, key: tuple[UUID, int], version: LoadedVersion) -> None:
        self._entries[key] = version
        self._entries.move_to_end(key)
        while len(self._entries) > self._size:
            self._failed_at.pop(self._entries.popitem(last=False)[0], None)
        rates = version.accounts.rates
        if rates is not None and rates.failed:
            self._failed_at[key] = time.monotonic()
        else:
            self._failed_at.pop(key, None)

    def _retry_rates(self, key: tuple[UUID, int]) -> bool:
        return key in self._failed_at and time.monotonic() - self._failed_at[key] > _RETRY_SECONDS
