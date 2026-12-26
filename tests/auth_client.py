"""Test clients that talk to the app the way its own pages do."""
from fastapi.testclient import TestClient

BASE_URL = "http://127.0.0.1:8000"
PASSWORD = "correct horse battery"


def anonymous_client(app, **kwargs) -> TestClient:
    return TestClient(app, base_url=BASE_URL, headers={"Sec-Fetch-Site": "same-origin"}, **kwargs)


def user_named(users, username="tester"):
    """The user, added if missing. The first user of a database may run importers."""
    found = next((u for u in users.list() if u.username == username), None)
    return found or users.add(username, PASSWORD).user


def signed_in_client(app, username="tester", **kwargs) -> TestClient:
    client = anonymous_client(app, **kwargs)
    client.cookies.set("pf_session", app.state.users.start_session(user_named(app.state.users, username).id))
    return client
