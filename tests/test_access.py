import re
import unittest

from personal_finance.api.main import create_app
from tests.auth_client import PASSWORD, anonymous_client, signed_in_client, user_named
from tests.db_support import reset_database, test_database_url

ANY_ID = "00000000-0000-0000-0000-000000000000"
SCRIPT = "def parse(file):\n    return None\n"


class AccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.addClassCleanup(cls.app.state.books.engine.dispose)
        cls.owner = signed_in_client(cls.app, "owner")
        cls.other = signed_in_client(cls.app, "other")
        cls.book = cls.owner.post("/api/books", json={"name": "Private"}).json()["id"]

    def routes(self):
        for path, operations in self.app.openapi()["paths"].items():
            self.assertTrue(path.startswith("/api/"), path)
            for method in operations:
                yield method.upper(), path

    def url(self, path, book_id):
        # Numbers for the {seq}s, ids for the rest.
        path = path.replace("{book_id}", book_id).replace("{seq}", "1")
        return re.sub(r"{\w+}", ANY_ID, path)

    def test_every_route_but_login_refuses_anonymous_requests(self):
        client = anonymous_client(self.app)
        checked = 0
        for method, path in self.routes():
            if path == "/api/auth/login":
                continue
            with self.subTest(f"{method} {path}"):
                self.assertEqual(client.request(method, self.url(path, self.book)).status_code, 401)
                checked += 1
        self.assertGreater(checked, 50)

    def test_every_book_route_hides_other_peoples_books(self):
        checked = 0
        for method, path in self.routes():
            if "{book_id}" not in path:
                continue
            with self.subTest(f"{method} {path}"):
                theirs = self.other.request(method, self.url(path, self.book))
                missing = self.other.request(method, self.url(path, ANY_ID))
                self.assertEqual((theirs.status_code, theirs.json()), (404, {"detail": "Book not found."}))
                self.assertEqual((missing.status_code, missing.json()), (theirs.status_code, theirs.json()))
                checked += 1
        self.assertGreater(checked, 40)
        self.assertEqual(self.owner.get(f"/api/books/{self.book}").json()["name"], "Private")

    def test_lists_only_your_books(self):
        self.assertEqual([b["id"] for b in self.owner.get("/api/books").json()], [self.book])
        self.assertEqual(signed_in_client(self.app, "newcomer").get("/api/books").json(), [])

    def test_a_restored_book_belongs_to_whoever_restores_it(self):
        blob = self.owner.get(f"/api/books/{self.book}/backup").content
        third = signed_in_client(self.app, "third")
        restored = third.post("/api/books/restore", files={"file": ("b.zip", blob)}).json()["id"]
        self.assertEqual([b["id"] for b in third.get("/api/books").json()], [restored])
        self.assertEqual(self.owner.get(f"/api/books/{restored}").status_code, 404)
        self.assertNotIn(b"owner", blob)

    def test_importers_need_permission(self):
        book = self.other.post("/api/books", json={"name": "Mine"}).json()["id"]
        base, file = f"/api/books/{book}", {"file": ("a.csv", b"x")}
        importer = {"base_update": None, "name": "I", "source": SCRIPT, "account_uid": ANY_ID}
        form = {"importer_uid": ANY_ID}
        for response in (
            self.other.post(f"{base}/importers", json=importer),
            self.other.patch(f"{base}/importers/{ANY_ID}", json=importer),
            self.other.post(f"{base}/importers/try", data={"source": SCRIPT}, files=file),
            self.other.post(f"{base}/imports/preview", data=form, files=file),
            self.other.post(f"{base}/imports", data=form, files=file),
        ):
            self.assertEqual(response.status_code, 403, response.request.url)
        self.assertEqual(self.other.get(f"{base}/importers").status_code, 200)
        self.app.state.users.set_can_run_importers("other", True)
        self.addCleanup(self.app.state.users.set_can_run_importers, "other", False)
        self.assertEqual(
            self.other.post(f"{base}/importers/try", data={"source": SCRIPT}, files=file).status_code, 200)


class RequestOriginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.addClassCleanup(cls.app.state.books.engine.dispose)
        cls.client = signed_in_client(cls.app)
        del cls.client.headers["Sec-Fetch-Site"]

    def create(self, **headers):
        return self.client.post("/api/books", json={"name": "B"}, headers=headers).status_code

    def test_writes_must_come_from_the_app(self):
        for site in ("cross-site", "same-site", "none"):
            self.assertEqual(self.create(**{"Sec-Fetch-Site": site}), 403)
        self.assertEqual(self.create(**{"Sec-Fetch-Site": "same-origin"}), 201)
        self.assertEqual(self.create(Origin="http://127.0.0.1:8000"), 201)
        for origin in ("http://evil.example", "null", "http://127.0.0.1:9000", "http://127.0.0.1:8000.evil.example"):
            self.assertEqual(self.create(Origin=origin), 403)
        self.assertEqual(self.create(), 403)
        # The browser's own verdict wins over Origin.
        self.assertEqual(self.create(**{"Sec-Fetch-Site": "cross-site", "Origin": "http://127.0.0.1:8000"}), 403)

    def test_login_from_another_site_is_refused(self):
        body = {"username": "tester", "password": PASSWORD}
        response = self.client.post("/api/auth/login", json=body, headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(response.status_code, 403)

    def test_unknown_hosts_are_refused(self):
        for host, status in (("evil.example", 400), ("evil.example:8000", 400), ("localhost:4200", 200),
                             ("127.0.0.1:8000", 200)):
            self.assertEqual(self.client.get("/api/books", headers={"Host": host}).status_code, status)


class LoginTests(unittest.TestCase):
    def setUp(self):
        reset_database().dispose()
        self.app = create_app(frontend_dir=None, database_url=test_database_url())
        self.addCleanup(self.app.state.books.engine.dispose)
        self.client = anonymous_client(self.app)

    def login(self, client=None, username="tester", password=PASSWORD):
        return (client or self.client).post("/api/auth/login", json={"username": username, "password": password})

    def test_no_accounts_yet(self):
        response = self.login()
        self.assertEqual(response.status_code, 409)
        self.assertIn("personal-finance users add", response.json()["detail"])

    def test_login_and_logout(self):
        user_named(self.app.state.users)
        response = self.login()
        self.assertEqual(response.json(), {"username": "tester", "can_run_importers": True})
        cookie = response.headers["set-cookie"]
        for part in ("pf_session=", "HttpOnly", "SameSite=lax", "Path=/"):
            self.assertIn(part, cookie)
        self.assertNotIn("Secure", cookie)
        self.assertEqual(self.client.get("/api/auth/me").json()["username"], "tester")

        token = self.client.cookies["pf_session"]
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 204)
        self.assertNotIn("pf_session", self.client.cookies)
        self.client.cookies.set("pf_session", token)  # a copied cookie is dead too
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_cookie_over_https(self):
        user_named(self.app.state.users)
        self.client.base_url = "https://127.0.0.1"
        cookie = self.login().headers["set-cookie"]
        self.assertTrue(cookie.startswith("__Host-pf_session="))
        self.assertIn("Secure", cookie)
        self.assertNotIn("Domain", cookie)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)

    def test_unknown_user_and_wrong_password_look_the_same(self):
        user_named(self.app.state.users)
        wrong, unknown = self.login(password="wrong password"), self.login(username="nobody")
        self.assertEqual((wrong.status_code, wrong.json()), (401, {"detail": "Wrong username or password."}))
        self.assertEqual((unknown.status_code, unknown.json()), (wrong.status_code, wrong.json()))

    def test_guessing_is_slowed_down(self):
        user_named(self.app.state.users)
        for _ in range(5):
            self.assertEqual(self.login(password="wrong password").status_code, 401)
        response = self.login()
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers)

    def test_logout_everywhere(self):
        user_named(self.app.state.users)
        other = anonymous_client(self.app)
        self.login()
        self.login(other)
        self.assertEqual(self.client.post("/api/auth/logout-everywhere").status_code, 204)
        self.assertEqual(other.get("/api/auth/me").status_code, 401)

    def test_change_password(self):
        user_named(self.app.state.users)
        other = anonymous_client(self.app)
        self.login()
        self.login(other)

        def change(current, new):
            return self.client.post("/api/auth/password", json={"current_password": current, "new_password": new})

        self.assertEqual(change("wrong password", "another long password").json()["detail"][0]["loc"],
                         ["body", "current_password"])
        self.assertEqual(change(PASSWORD, "short").json()["detail"],
                         [{"loc": ["body", "new_password"], "msg": "Use at least 12 characters."}])
        self.assertEqual(change(PASSWORD, "another long password").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)
        self.assertEqual(other.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.login(other).status_code, 401)
        self.assertEqual(self.login(other, password="another long password").status_code, 200)


if __name__ == "__main__":
    unittest.main()
