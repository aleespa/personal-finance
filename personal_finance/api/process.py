"""Protects the server process from the importer scripts it starts."""
import ctypes
import sys

_PR_SET_DUMPABLE = 4  # linux/prctl.h


def hide_from_children() -> None:
    """Stop other processes of the same user reading this one's environment and memory.

    An importer script runs as the same user, so on Linux it could otherwise read
    DATABASE_URL from /proc/<server>/environ. This isn't a sandbox: a script can still use
    the network and read any file the server can, so the password must not be in one.
    """
    if sys.platform == "linux":
        ctypes.CDLL(None, use_errno=True).prctl(_PR_SET_DUMPABLE, 0, 0, 0, 0)
