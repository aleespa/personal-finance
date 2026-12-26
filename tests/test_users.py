import contextlib
import io
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import sqlalchemy as sa

from personal_finance.api import main as main_module
from personal_finance.auth.passwords import PasswordInvalid
from personal_finance.auth.repository import (
    SESSION_IDLE, UsernameInvalid, UserNotFound, UserRepository,
)
from personal_finance.auth.throttle import LoginThrottle, TooManyAttempts
from personal_finance.books.repository import BookRepository
from personal_finance.db import tables
from personal_finance.db.migrate import upgrade
from tests.auth_client import PASSWORD
from tests.db_support import reset_database, test_database_url


class UserRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.engine = reset_database()
        self.addCleanup(self.engine.dispose)
        self.users = UserRepository(self.engine)

    def test_first_user_takes_books_without_an_owner(self):
        books = BookRepository(self.engine)
        old = books.create_book("Old")
        first = self.users.add("Robin", PASSWORD)
        self.assertEqual((first.claimed_books, first.user.can_run_importers), (1, True))
        self.assertTrue(books.is_owner(old.id, first.user.id))

        books.create_book("Stray")
        second = self.users.add("Sam", PASSWORD)
        self.assertEqual((second.claimed_books, second.user.can_run_importers), (0, False))
        self.assertEqual(books.list_books(second.user.id), [])

    def test_invalid_usernames_and_passwords(self):
        self.users.add("Robin", PASSWORD)
        for name in ("", "  ", "two words", "x" * 65, "robin", " ROBIN ", "a\nb"):
            with self.subTest(name), self.assertRaises(UsernameInvalid):
                self.users.add(name, PASSWORD)
        for password in ("", "short", "x" * 257):
            with self.subTest(password[:5]), self.assertRaises(PasswordInvalid):
                self.users.add("sam", password)

    def test_check_password(self):
        added = self.users.add("Robin", PASSWORD).user
        self.assertEqual(self.users.check_password("robin", PASSWORD), added)
        self.assertIsNone(self.users.check_password("robin", PASSWORD + "x"))
        self.assertIsNone(self.users.check_password("nobody", PASSWORD))
        # The stand-in hash for unknown names must not be a way in.
        self.assertIsNone(self.users.check_password("nobody", "no user has this password"))
        self.assertIsNone(self.users.check_password("robin", "x" * 100_000))

    def test_passwords_and_tokens_are_stored_hashed(self):
        user = self.users.add("robin", PASSWORD).user
        token = self.users.start_session(user.id)
        with self.engine.connect() as conn:
            stored = conn.execute(sa.select(tables.users.c.password_hash)).scalar_one()
            token_hash = conn.execute(sa.select(tables.sessions.c.token_hash)).scalar_one()
        self.assertTrue(stored.startswith("$argon2id$"))
        self.assertNotIn(token, token_hash)

    def _age(self, **values):
        with self.engine.begin() as conn:
            conn.execute(sa.update(tables.sessions).values(**values))

    def test_session_expires_when_idle_and_is_extended_by_use(self):
        user = self.users.add("robin", PASSWORD).user
        token = self.users.start_session(user.id)
        now = datetime.now(timezone.utc)
        self._age(last_seen_at=now - timedelta(days=29), expires_at=now + timedelta(days=1))
        self.assertEqual(self.users.session_user(token), user)
        with self.engine.connect() as conn:
            expires = conn.execute(sa.select(tables.sessions.c.expires_at)).scalar_one()
        self.assertAlmostEqual(expires - now, SESSION_IDLE, delta=timedelta(minutes=1))

        self._age(expires_at=now - timedelta(seconds=1))
        self.assertIsNone(self.users.session_user(token))
        self.users.start_session(user.id)
        with self.engine.connect() as conn:
            left = conn.execute(sa.select(sa.func.count()).select_from(tables.sessions)).scalar_one()
        self.assertEqual(left, 1)

    def test_new_password_and_disabling_end_sessions(self):
        user = self.users.add("robin", PASSWORD).user
        kept, other = self.users.start_session(user.id), self.users.start_session(user.id)
        self.users.set_password("robin", "another long password", keep_token=kept)
        self.assertEqual(self.users.session_user(kept), user)
        self.assertIsNone(self.users.session_user(other))
        self.assertIsNone(self.users.check_password("robin", PASSWORD))

        self.users.set_disabled("robin", True)
        self.assertIsNone(self.users.session_user(kept))
        self.assertIsNone(self.users.check_password("robin", "another long password"))
        self.users.set_disabled("robin", False)
        self.assertIsNotNone(self.users.check_password("robin", "another long password"))
        with self.assertRaises(UserNotFound):
            self.users.set_disabled("nobody", True)


class MigrationTests(unittest.TestCase):
    def test_books_from_before_users_survive_and_go_to_the_first_user(self):
        engine = reset_database(upgrade_to="0002")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(sa.text(
                "INSERT INTO books (id, name, created_at) VALUES (gen_random_uuid(), 'Old', now())"
            ))
        upgrade(test_database_url())
        user = UserRepository(engine).add("robin", PASSWORD).user
        self.assertEqual([b.name for b in BookRepository(engine).list_books(user.id)], ["Old"])


class ThrottleTests(unittest.TestCase):
    def test_one_attempt_a_minute_after_five_failures(self):
        now = [0.0]
        throttle = LoginThrottle(clock=lambda: now[0])
        for _ in range(5):
            throttle.attempt("Robin")
        with self.assertRaises(TooManyAttempts) as caught:
            throttle.attempt(" robin ")
        self.assertEqual(caught.exception.retry_after, 60)
        throttle.attempt("sam")  # others are unaffected
        now[0] = 60
        throttle.attempt("robin")
        with self.assertRaises(TooManyAttempts):
            throttle.attempt("robin")
        now[0] = 120
        throttle.attempt("robin")
        throttle.succeeded("robin")
        for _ in range(5):
            throttle.attempt("robin")


class UsersCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()

    def run_command(self, *argv, passwords=()):
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch("sys.argv", ["personal-finance", "users", *argv]),
            mock.patch.object(main_module, "database_url", return_value=test_database_url()),
            mock.patch.object(main_module.uvicorn, "run") as run,
            mock.patch("personal_finance.auth.cli.getpass.getpass", side_effect=list(passwords)),
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as exit_,
        ):
            main_module.main()
        run.assert_not_called()
        return exit_.exception.code, out.getvalue(), err.getvalue()

    def test_commands(self):
        self.assertEqual(self.run_command("add", "robin", passwords=[PASSWORD, "different password"]),
                         (1, "", "The passwords don't match.\n"))
        self.assertEqual(self.run_command("add", "robin", passwords=[PASSWORD] * 2), (0, "Added robin.\n", ""))
        self.assertEqual(self.run_command("add", "sam", passwords=[PASSWORD] * 2)[0], 0)
        self.assertEqual(self.run_command("list")[1], "robin (importers)\nsam\n")
        self.assertEqual(self.run_command("importers", "sam", "on")[0], 0)
        self.assertEqual(self.run_command("importers", "robin", "off")[0], 0)
        self.assertEqual(self.run_command("disable", "robin")[0], 0)
        self.assertEqual(self.run_command("list")[1], "robin (disabled)\nsam (importers)\n")
        self.assertEqual(self.run_command("set-password", "nobody", passwords=[PASSWORD] * 2),
                         (1, "", "There is no user called nobody.\n"))


if __name__ == "__main__":
    unittest.main()
