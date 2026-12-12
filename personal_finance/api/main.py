import argparse
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

import sqlalchemy as sa
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from personal_finance.api.books_routes import router as books_router
from personal_finance.api.edit_routes import router as edit_router
from personal_finance.api.import_routes import router as import_router
from personal_finance.api.investment_routes import router as investment_router
from personal_finance.api.routes import router
from personal_finance.api.versions import VersionCache
from personal_finance.books.backup import BackupInvalid
from personal_finance.books.editing import EditInvalid, NeedsConfirmation
from personal_finance.books.repository import (
    BookNotFound, BookRepository, InvalidClosure, StaleUpdate,
)
from personal_finance.db import migrate
from personal_finance.db.session import database_url, make_engine
from personal_finance.paths import PROJECT_ROOT

FRONTEND_DIR = PROJECT_ROOT / "web" / "dist" / "web" / "browser"


def create_app(
    frontend_dir: Optional[Path] = FRONTEND_DIR, database_url: Optional[str] = None
) -> FastAPI:
    app = FastAPI(title="Personal Finance")
    # make_engine doesn't connect until the first query.
    app.state.books = BookRepository(make_engine(database_url or _default_database_url()))
    app.state.versions = VersionCache(app.state.books)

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

    app.include_router(books_router, prefix="/api")
    app.include_router(edit_router, prefix="/api")
    app.include_router(import_router, prefix="/api")
    app.include_router(investment_router, prefix="/api")
    app.include_router(router, prefix="/api")
    _mount_frontend(app, frontend_dir)
    return app


def _default_database_url() -> str:
    return database_url()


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
            return FileResponse(file)
        return FileResponse(root / "index.html")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the personal finance web UI.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    args = parser.parse_args()

    host = "127.0.0.1"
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
    if not args.no_browser:
        threading.Thread(
            target=_open_when_ready, args=(host, args.port), daemon=True
        ).start()
    uvicorn.run(create_app(), host=host, port=args.port)


def _open_when_ready(host: str, port: int, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            socket.create_connection((host, port), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.2)
    webbrowser.open(f"http://{host}:{port}")
