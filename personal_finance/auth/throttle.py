"""Slows down password guessing, per username. Kept in memory: one server process."""
import math
import threading
import time
from collections import OrderedDict

FREE_ATTEMPTS = 5
WAIT_SECONDS = 60
MAX_NAMES = 10_000


class TooManyAttempts(Exception):
    def __init__(self, retry_after: int):
        super().__init__(f"Too many attempts. Try again in {retry_after} seconds.")
        self.retry_after = retry_after


class LoginThrottle:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._failures: OrderedDict[str, tuple[int, float]] = OrderedDict()  # name -> count, last attempt
        self._lock = threading.Lock()

    def attempt(self, username: str) -> None:
        """Count an attempt before its password is checked, so parallel guesses all count."""
        key = username.strip().lower()
        with self._lock:
            now = self._clock()
            count, last = self._failures.get(key, (0, now))
            wait = last + WAIT_SECONDS - now
            if count >= FREE_ATTEMPTS and wait > 0:
                raise TooManyAttempts(math.ceil(wait))
            self._failures[key] = (count + 1, now)
            self._failures.move_to_end(key)
            while len(self._failures) > MAX_NAMES:
                self._failures.popitem(last=False)

    def succeeded(self, username: str) -> None:
        with self._lock:
            self._failures.pop(username.strip().lower(), None)
