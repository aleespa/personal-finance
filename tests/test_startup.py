import contextlib
import io
import unittest
from unittest import mock

import sqlalchemy as sa

from personal_finance.api import main as main_module
from personal_finance.db import session

URL = "postgresql+psycopg://pf:secret@127.0.0.1:5432/personal_finance"


class MakeEngineTests(unittest.TestCase):
    def test_connect_times_out(self):
        with mock.patch.object(session.sa, "create_engine") as create:
            session.make_engine(URL)
        self.assertEqual({"connect_timeout": 5}, create.call_args.kwargs["connect_args"])


class MainTests(unittest.TestCase):
    def run_main(self, upgrade):
        calls = mock.Mock()
        stderr = io.StringIO()
        with (
            mock.patch("sys.argv", ["personal-finance"]),
            mock.patch.object(main_module, "database_url", return_value=URL),
            mock.patch.object(main_module.migrate, "upgrade", side_effect=upgrade) as up,
            mock.patch.object(main_module.threading, "Thread") as thread,
            mock.patch.object(main_module.uvicorn, "run") as run,
            mock.patch.object(main_module, "create_app"),
            contextlib.redirect_stderr(stderr),
        ):
            calls.attach_mock(up, "upgrade")
            calls.attach_mock(thread, "thread")
            calls.attach_mock(run, "run")
            try:
                main_module.main()
                code = None
            except SystemExit as exit_:
                code = exit_.code
        return code, stderr.getvalue(), calls

    def test_unreachable_postgres_prints_a_hint_and_exits(self):
        error = sa.exc.OperationalError("connect", {}, Exception("connection refused"))
        code, stderr, calls = self.run_main(error)
        self.assertNotIn(code, (None, 0))
        self.assertIn(
            "Postgres is not reachable at postgresql+psycopg://pf:***@127.0.0.1:5432/"
            "personal_finance; start it with: docker compose up -d",
            stderr,
        )
        self.assertNotIn("secret", stderr)
        self.assertEqual(["upgrade"], [c[0] for c in calls.mock_calls])

    def test_browser_opens_only_after_migrations(self):
        code, _, calls = self.run_main(None)
        self.assertIsNone(code)
        names = [c[0] for c in calls.mock_calls]
        self.assertEqual("upgrade", names[0])
        self.assertIn("thread", names)
        self.assertLess(names.index("thread"), names.index("run"))


if __name__ == "__main__":
    unittest.main()
