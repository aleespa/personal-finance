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


def make_engine(url: str) -> sa.Engine:
    return sa.create_engine(url, pool_pre_ping=True)
