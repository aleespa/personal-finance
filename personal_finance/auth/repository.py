"""Users and their sessions."""
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import sqlalchemy as sa

from personal_finance.auth.passwords import check_new_password, hash_password, verify_password
from personal_finance.db import tables

SESSION_IDLE = timedelta(days=30)
# How stale last_seen_at may get, so that not every request writes to the database.
_TOUCH_EVERY = timedelta(hours=1)


class UsernameInvalid(ValueError):
    pass


class UserNotFound(Exception):
    pass


@dataclass(frozen=True)
class User:
    id: UUID
    username: str
    can_run_importers: bool
    disabled: bool


@dataclass(frozen=True)
class AddedUser:
    user: User
    claimed_books: int  # Books from before there were users, given to the first one


_USER_COLUMNS = [
    tables.users.c.id, tables.users.c.username, tables.users.c.can_run_importers,
    tables.users.c.disabled_at.is_not(None).label("disabled"),
]


def _user(row) -> User:
    return User(row.id, row.username, row.can_run_importers, row.disabled)


def _named(username: str):
    return sa.func.lower(tables.users.c.username) == username.strip().lower()


def _token_hash(token: str) -> str:
    # The token is 256 random bits, so a fast hash is enough.
    return hashlib.sha256(token.encode()).hexdigest()


class UserRepository:
    def __init__(self, engine: sa.Engine):
        self.engine = engine

    # Users

    def add(self, username: str, password: str) -> AddedUser:
        """Add a user. The first one may run importers and gets every Book without an owner."""
        username = username.strip()
        if not username or len(username) > 64 or not username.isprintable() or " " in username:
            raise UsernameInvalid("A username has 1 to 64 characters and no spaces.")
        check_new_password(password)
        password_hash = hash_password(password)
        with self.engine.begin() as conn:
            conn.execute(sa.text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
            if conn.execute(sa.select(tables.users.c.id).where(_named(username))).first():
                raise UsernameInvalid(f"There is already a user called {username}.")
            first = conn.execute(sa.select(tables.users.c.id).limit(1)).first() is None
            user_id = uuid4()
            conn.execute(sa.insert(tables.users).values(
                id=user_id, username=username, password_hash=password_hash, can_run_importers=first,
                created_at=datetime.now(timezone.utc),
            ))
            claimed = 0
            if first:
                claimed = conn.execute(
                    sa.update(tables.books).where(tables.books.c.owner_id.is_(None)).values(owner_id=user_id)
                ).rowcount
            return AddedUser(User(user_id, username, first, False), claimed)

    def any_users(self) -> bool:
        with self.engine.connect() as conn:
            return conn.execute(sa.select(tables.users.c.id).limit(1)).first() is not None

    def list(self) -> list[User]:
        with self.engine.connect() as conn:
            rows = conn.execute(sa.select(*_USER_COLUMNS).order_by(tables.users.c.created_at)).all()
        return [_user(r) for r in rows]

    def set_password(self, username: str, password: str, keep_token: str | None = None) -> None:
        """Change a password and end the user's sessions, except the one of ``keep_token``."""
        check_new_password(password)
        password_hash = hash_password(password)
        with self.engine.begin() as conn:
            user_id = self._update(conn, username, password_hash=password_hash)
            ended = sa.delete(tables.sessions).where(tables.sessions.c.user_id == user_id)
            if keep_token is not None:
                ended = ended.where(tables.sessions.c.token_hash != _token_hash(keep_token))
            conn.execute(ended)

    def set_disabled(self, username: str, disabled: bool) -> None:
        with self.engine.begin() as conn:
            user_id = self._update(conn, username, disabled_at=datetime.now(timezone.utc) if disabled else None)
            conn.execute(sa.delete(tables.sessions).where(tables.sessions.c.user_id == user_id))

    def set_can_run_importers(self, username: str, allowed: bool) -> None:
        with self.engine.begin() as conn:
            self._update(conn, username, can_run_importers=allowed)

    def _update(self, conn, username: str, **values) -> UUID:
        user_id = conn.execute(
            sa.update(tables.users).where(_named(username)).values(**values).returning(tables.users.c.id)
        ).scalar_one_or_none()
        if user_id is None:
            raise UserNotFound(f"There is no user called {username}.")
        return user_id

    def check_password(self, username: str, password: str) -> User | None:
        """The user, or None for an unknown name, a wrong password or a disabled user."""
        with self.engine.connect() as conn:
            row = conn.execute(
                sa.select(*_USER_COLUMNS, tables.users.c.password_hash).where(_named(username))
            ).one_or_none()
        valid = verify_password(password, row.password_hash if row else None)
        return _user(row) if valid and not row.disabled else None

    # Sessions

    def start_session(self, user_id: UUID) -> str:
        """A new session's token. Only its hash is stored."""
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        with self.engine.begin() as conn:
            conn.execute(sa.delete(tables.sessions).where(tables.sessions.c.expires_at <= now))
            conn.execute(sa.insert(tables.sessions).values(
                token_hash=_token_hash(token), user_id=user_id, created_at=now, last_seen_at=now,
                expires_at=now + SESSION_IDLE,
            ))
        return token

    def session_user(self, token: str) -> User | None:
        """The signed-in user, or None. Using a session keeps it alive."""
        now = datetime.now(timezone.utc)
        sessions = tables.sessions
        with self.engine.connect() as conn:
            row = conn.execute(
                sa.select(*_USER_COLUMNS, sessions.c.last_seen_at)
                .join(sessions, sessions.c.user_id == tables.users.c.id)
                .where(
                    sessions.c.token_hash == _token_hash(token), sessions.c.expires_at > now,
                    tables.users.c.disabled_at.is_(None),
                )
            ).one_or_none()
            if row is None:
                return None
            if now - row.last_seen_at > _TOUCH_EVERY:
                conn.execute(
                    sa.update(sessions).where(sessions.c.token_hash == _token_hash(token))
                    .values(last_seen_at=now, expires_at=now + SESSION_IDLE)
                )
                conn.commit()
        return _user(row)

    def end_session(self, token: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(sa.delete(tables.sessions).where(tables.sessions.c.token_hash == _token_hash(token)))

    def end_all_sessions(self, user_id: UUID) -> None:
        with self.engine.begin() as conn:
            conn.execute(sa.delete(tables.sessions).where(tables.sessions.c.user_id == user_id))
