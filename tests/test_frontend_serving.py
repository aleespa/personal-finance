import tempfile
import unittest
from pathlib import Path

from personal_finance.api.main import create_app
from tests.auth_client import anonymous_client

DUMMY_URL = "postgresql+psycopg://x:x@127.0.0.1:1/x"


class FrontendServingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dist = Path(self._tmp.name) / "browser"
        self.dist.mkdir()
        (self.dist / "index.html").write_text("<app-root>index</app-root>")
        (self.dist / "main.js").write_text("console.log('main')")
        (Path(self._tmp.name) / "secret.txt").write_text("outside")
        self.client = anonymous_client(create_app(frontend_dir=self.dist, database_url=DUMMY_URL))

    def tearDown(self):
        self._tmp.cleanup()

    def test_index(self):
        self.assertIn("index", self.client.get("/").text)

    def test_static_file(self):
        self.assertIn("main", self.client.get("/main.js").text)

    def test_only_hashed_files_are_cached(self):
        (self.dist / "chunk-B-qwKfY_.js").write_text("hashed")
        def cached(path):
            return self.client.get(path).headers["cache-control"]
        self.assertIn("immutable", cached("/chunk-B-qwKfY_.js"))
        # A chunk from an earlier build is answered with index.html, which must not stick.
        for path in ("/", "/main.js", "/accounts", "/chunk-OLDBUILD.js"):
            self.assertEqual(cached(path), "no-cache", path)

    def test_large_files_are_compressed(self):
        (self.dist / "big.js").write_text("x" * 5000)
        response = self.client.get("/big.js", headers={"Accept-Encoding": "gzip"})
        self.assertEqual((response.headers["content-encoding"], len(response.text)), ("gzip", 5000))
        self.assertNotIn("content-encoding", self.client.get("/main.js").headers)

    def test_deep_link_falls_back_to_index(self):
        response = self.client.get("/accounts")
        self.assertEqual(response.status_code, 200)
        self.assertIn("index", response.text)

    def test_unknown_api_path_is_not_swallowed(self):
        self.assertEqual(self.client.get("/api/nope").status_code, 404)

    def test_path_traversal_serves_index(self):
        response = self.client.get("/..%2Fsecret.txt")
        self.assertNotIn("outside", response.text)

    def test_missing_build_shows_instructions(self):
        client = anonymous_client(create_app(frontend_dir=Path(self._tmp.name) / "missing", database_url=DUMMY_URL))
        self.assertIn("npm run build", client.get("/").text)


if __name__ == "__main__":
    unittest.main()
