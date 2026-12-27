import os

import sqlalchemy as sa
from dotenv import load_dotenv

from personal_finance.paths import PROJECT_ROOT


def database_url() -> str:
    load_dotenv(PROJECT_ROOT / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Set DATABASE_URL in .env (see .env.example)")
    return url


def make_engine(url: str | None = None) -> sa.Engine:
    """An engine for ``url``, by default the configured database."""
    # Fail fast when Postgres isn't running instead of waiting on the OS timeout.
    return sa.create_engine(url or database_url(), pool_pre_ping=True, connect_args={"connect_timeout": 5})
