"""An LRU of built dashboard versions, shared by the sync endpoints."""
import threading
from collections import OrderedDict
from uuid import UUID

from personal_finance.books.repository import BookRepository, VersionNotFound
from personal_finance.books.version import LoadedVersion, build_version


class VersionCache:
    def __init__(self, repo: BookRepository, size: int = 8):
        self._repo = repo
        self._size = size
        self._entries: OrderedDict[tuple[UUID, int], LoadedVersion] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, book_id: UUID, seq: int) -> LoadedVersion:
        # Always ask the database, even on a hit: an undone version is never served.
        update = self._repo.get_update(book_id, seq)
        if update.undone:
            raise VersionNotFound(f"Version {seq} was undone")
        key = (book_id, seq)
        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
                return self._entries[key]
            content = self._repo.load_content(book_id, seq)
            if not content.accounts:
                raise VersionNotFound("This version has no accounts.")
            version = build_version(content, update.as_of, book_id, seq)
            self._entries[key] = version
            while len(self._entries) > self._size:
                self._entries.popitem(last=False)
            return version

    def put(self, version: LoadedVersion) -> None:
        """Keep a version that was built elsewhere, so it isn't built again."""
        with self._lock:
            self._entries[(version.book_id, version.seq)] = version
            self._entries.move_to_end((version.book_id, version.seq))
            while len(self._entries) > self._size:
                self._entries.popitem(last=False)

    def forget(self, book_id: UUID) -> None:
        with self._lock:
            for key in [k for k in self._entries if k[0] == book_id]:
                del self._entries[key]
