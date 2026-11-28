import os

import sqlalchemy as sa

from personal_finance.db.migrate import upgrade
from personal_finance.db.session import make_engine

_DEFAULT = "postgresql+psycopg://pf:pf@127.0.0.1:5432/personal_finance_test"


def test_database_url() -> str:
    return os.environ.get("TEST_DATABASE_URL", _DEFAULT)


def reset_database(url: str | None = None, upgrade_to: str = "head") -> sa.Engine:
    """Recreate an empty, fully migrated test database. Never skips."""
    url = url or test_database_url()
    parsed = sa.engine.make_url(url)
    if not (parsed.database or "").endswith("_test"):
        raise RuntimeError(
            f"Refusing to reset database {parsed.database!r}: its name must end with '_test'"
        )
    try:
        admin = make_engine(parsed.set(database="postgres").render_as_string(hide_password=False))
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            exists = conn.execute(
                sa.text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": parsed.database}
            ).scalar()
            if not exists:
                conn.execute(sa.text(f'CREATE DATABASE "{parsed.database}"'))
        admin.dispose()
        engine = make_engine(url)
        with engine.begin() as conn:
            conn.execute(sa.text("DROP SCHEMA public CASCADE"))
            conn.execute(sa.text("CREATE SCHEMA public"))
    except sa.exc.OperationalError as exc:
        raise RuntimeError(
            f"Postgres is not reachable at {parsed.render_as_string()}. Start it with: docker compose up -d"
        ) from exc
    upgrade(url, upgrade_to)
    return engine
