"""Password hashing (Argon2id) and the rules a new password must meet."""
import threading

from pwdlib import PasswordHash

MIN_LENGTH = 12
MAX_LENGTH = 256  # hashing cost grows with the input, so an endless password is refused

_HASHER = PasswordHash.recommended()
# Each hash takes 64 MiB, so a burst of logins must not run them all at once.
_SLOTS = threading.BoundedSemaphore(2)


class PasswordInvalid(ValueError):
    pass


def check_new_password(password: str) -> None:
    if len(password) < MIN_LENGTH:
        raise PasswordInvalid(f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        raise PasswordInvalid(f"Use at most {MAX_LENGTH} characters.")


def hash_password(password: str) -> str:
    with _SLOTS:
        return _HASHER.hash(password)


# Checked when the username is unknown, so that takes as long as a wrong password.
_DUMMY_HASH = hash_password("no user has this password")


def verify_password(password: str, password_hash: str | None) -> bool:
    if len(password) > MAX_LENGTH:
        return False
    with _SLOTS:
        valid = _HASHER.verify(password, password_hash or _DUMMY_HASH)
    return valid and password_hash is not None
