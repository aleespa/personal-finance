"""Who may call the API: same-origin writes, the signed-in user and the owner of a Book."""
import os
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from personal_finance.auth.repository import User
from personal_finance.books.repository import BookNotFound

# Names this server answers to. Any other Host is a web page trying to reach it
# through a domain that resolves to this machine (DNS rebinding).
LOCAL_HOSTS = ["127.0.0.1", "localhost"]


def allowed_hosts() -> list[str]:
    """The local names plus those in PF_ALLOWED_HOSTS (comma separated), for a server."""
    extra = [h.strip().lower() for h in os.environ.get("PF_ALLOWED_HOSTS", "").split(",") if h.strip()]
    for host in extra:
        if any(c in host for c in "*/: "):
            raise RuntimeError(
                f"PF_ALLOWED_HOSTS takes plain names such as books.example.net, not {host!r}."
            )
    return LOCAL_HOSTS + extra


_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# The database decides when a session ends; the cookie just has to outlive it.
_COOKIE_SECONDS = 400 * 24 * 3600


class SameOriginWrites:
    """Refuses requests that change data unless they come from the app's own pages."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        writes = scope["type"] == "http" and scope["method"] not in _SAFE_METHODS
        if writes and not _same_origin(Headers(scope=scope)):
            response = JSONResponse({"detail": "This request didn't come from the app."}, status_code=403)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _same_origin(headers: Headers) -> bool:
    site = headers.get("sec-fetch-site")
    if site is not None:
        return site == "same-origin"
    origin = headers.get("origin")
    return origin is not None and urlsplit(origin).netloc == headers.get("host")


def _cookie_name(request: Request) -> str:
    # Browsers only accept the __Host- prefix on a Secure cookie, so only over HTTPS.
    return "__Host-pf_session" if request.url.scheme == "https" else "pf_session"


def session_token(request: Request) -> str | None:
    return request.cookies.get(_cookie_name(request))


def set_session_cookie(request: Request, response, token: str) -> None:
    response.set_cookie(
        _cookie_name(request), token, max_age=_COOKIE_SECONDS, path="/", httponly=True, samesite="lax",
        secure=request.url.scheme == "https",
    )


def clear_session_cookie(request: Request, response) -> None:
    response.delete_cookie(
        _cookie_name(request), path="/", httponly=True, samesite="lax", secure=request.url.scheme == "https",
    )


def require_access(request: Request) -> User:
    """Runs before every API route except login: a signed-in user, on a Book of their own."""
    token = session_token(request)
    user = request.app.state.users.session_user(token) if token else None
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    book_id = request.path_params.get("book_id")
    if book_id is not None:
        try:
            book = UUID(book_id)
        except ValueError:
            return user  # the route itself reports the malformed id
        # The same answer as for a Book that doesn't exist, so ids can't be probed.
        if not request.app.state.books.is_owner(book, user.id):
            raise BookNotFound(book)
    return user


CurrentUser = Annotated[User, Depends(require_access)]


def require_importers(user: CurrentUser) -> None:
    """For routes that save or run a script: it runs with the server's own access."""
    if not user.can_run_importers:
        raise HTTPException(403, "Your account isn't allowed to run importers.")
