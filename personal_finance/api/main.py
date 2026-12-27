import argparse
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

import sqlalchemy as sa
import uvicorn
from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from personal_finance.api.auth_routes import login_router, router as auth_router
from personal_finance.api.books_routes import router as books_router
from personal_finance.api.edit_routes import router as edit_router
from personal_finance.api.import_routes import router as import_router
from personal_finance.api.investment_routes import router as investment_router
from personal_finance.api.routes import router
from personal_finance.api.process import hide_from_children
from personal_finance.api.security import SameOriginWrites, allowed_hosts, require_access
from personal_finance.api.versions import VersionCache
from personal_finance.auth.cli import add_users_command, run_users_command
from personal_finance.auth.repository import UserRepository
from personal_finance.auth.throttle import LoginThrottle, TooManyAttempts
from personal_finance.books.backup import BackupInvalid
from personal_finance.books.editing import EditInvalid, NeedsConfirmation
from personal_finance.books.repository import (
    BookNotFound, BookRepository, InvalidClosure, StaleUpdate,
)
from personal_finance.db import migrate
from personal_finance.db.session import database_url, make_engine
from personal_finance.paths import PROJECT_ROOT

FRONTEND_DIR = PROJECT_ROOT / "web" / "dist" / "web" / "browser"
# The build puts a hash of the content in these names (main-B1N9czFx.js), so a browser can keep
# them for good. Everything else, index.html above all, is asked for again.
_HASHED_NAME = re.compile(r"-[\w-]{8}\.(js|css)$")
_KEEP = "public, max-age=31536000, immutable"


def create_app(
    frontend_dir: Optional[Path] = FRONTEND_DIR, database_url: Optional[str] = None
) -> FastAPI:
    # The API docs need no login, so a server turns them off.
    docs = {} if os.environ.get("PF_API_DOCS", "on") != "off" else {"openapi_url": None}
    app = FastAPI(title="Personal Finance", **docs)
    # make_engine doesn't connect until the first query.
    app.state.books = BookRepository(make_engine(database_url))
    app.state.versions = VersionCache(app.state.books)
    app.state.users = UserRepository(app.state.books.engine)
    app.state.throttle = LoginThrottle()
    # Charts, tables and scripts shrink three to twenty times, which counts away from localhost.
    app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)
    app.add_middleware(SameOriginWrites)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts(), www_redirect=False)

    @app.exception_handler(TooManyAttempts)
    def too_many_attempts(request, exc):
        return JSONResponse(
            {"detail": str(exc)}, status_code=429, headers={"Retry-After": str(exc.retry_after)}
        )

    @app.exception_handler(BookNotFound)
    def book_not_found(request, exc):
        return JSONResponse({"detail": "Book not found."}, status_code=404)

    @app.exception_handler(BackupInvalid)
    def backup_invalid(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(InvalidClosure)
    def invalid_closure(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(StaleUpdate)
    def stale_update(request, exc):
        return JSONResponse(
            {"detail": "This Book changed since you opened it. Reload to see the latest version."},
            status_code=409,
        )

    @app.exception_handler(EditInvalid)
    def edit_invalid(request, exc):
        problems = [{"loc": list(loc), "msg": msg} for loc, msg in exc.problems]
        return JSONResponse({"detail": problems}, status_code=422)

    @app.exception_handler(NeedsConfirmation)
    def needs_confirmation(request, exc):
        return JSONResponse({"detail": exc.message}, status_code=409)

    # Every route but login goes in here, so a new one is protected by default.
    protected = APIRouter(dependencies=[Depends(require_access)])
    for part in (auth_router, books_router, edit_router, import_router, investment_router, router):
        protected.include_router(part)
    app.include_router(login_router, prefix="/api")
    app.include_router(protected, prefix="/api")
    _mount_frontend(app, frontend_dir)
    return app


def _mount_frontend(app: FastAPI, frontend_dir: Optional[Path]) -> None:
    if frontend_dir is None or not (frontend_dir / "index.html").is_file():
        @app.get("/", include_in_schema=False)
        def frontend_missing():
            return HTMLResponse(
                "<p>The web UI has not been built. Run <code>npm ci</code> and "
                "<code>npm run build</code> in <code>web/</code>, then restart.</p>"
            )
        return

    root = frontend_dir.resolve()

    # Registered after the API router, so it only sees paths the API didn't
    # match. Real files are served as-is; anything else gets index.html so
    # Angular's router can handle deep links like /accounts.
    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        file = (root / path).resolve()
        if path and file.is_file() and file.is_relative_to(root):
            hashed = _HASHED_NAME.search(file.name)
            return FileResponse(file, headers={"Cache-Control": _KEEP if hashed else "no-cache"})
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the personal finance web UI.")
    parser.add_argument(
        "--host", default="127.0.0.1",
        help="address to listen on (default: this computer only; 0.0.0.0 is for containers)",
    )
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    add_users_command(parser.add_subparsers(dest="command", metavar="users"))
    args = parser.parse_args()

    hide_from_children()
    url = database_url()
    try:
        migrate.upgrade(url)
    except sa.exc.OperationalError:
        shown = sa.engine.make_url(url).render_as_string(hide_password=True)
        print(
            f"Postgres is not reachable at {shown}; start it with: docker compose up -d",
            file=sys.stderr,
        )
        sys.exit(1)
    if args.command == "users":
        sys.exit(run_users_command(args, url))
    app = create_app()
    if not app.state.users.any_users():
        print("There are no accounts yet. Create yours with: uv run personal-finance users add <name>")
    if not args.no_browser:
        threading.Thread(
            target=_open_when_ready, args=(args.host, args.port), daemon=True
        ).start()
    uvicorn.run(app, host=args.host, port=args.port)


def _open_when_ready(host: str, port: int, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            socket.create_connection((host, port), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.2)
    webbrowser.open(f"http://{host}:{port}")
