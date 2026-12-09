from fastapi.testclient import TestClient
from app import create_app


def make_client(tmp_path):
    # Each test gets its own app and its own database file.
    return TestClient(create_app(tmp_path / "test.db"))


def sign_up(client, username="tester", password="secret"):
    return client.post(
        "/create_user",
        data={"username": username, "password": password, "confirm": password},
    )


def log_in(client, username="tester", password="secret"):
    return client.post("/login", data={"username": username, "password": password})


def test_sign_up_log_in_and_post(tmp_path):
    with make_client(tmp_path) as client:
        sign_up(client)
        log_in(client)
        client.post("/create_message", data={"message": "hello from the test"})
        feed = client.get("/").text
        assert "hello from the test" in feed
        assert "tester" in feed


def test_rejected_requests(tmp_path):
    with make_client(tmp_path) as client:
        sign_up(client)

        # Wrong password: still logged out.
        log_in(client, password="wrong")
        page = client.get("/create_message", follow_redirects=False)
        assert page.status_code == 303  # redirected to login

        # Logged-out post never reaches the feed.
        client.post("/create_message", data={"message": "sneaky post"})
        assert "sneaky post" not in client.get("/").text


def test_sql_injection(tmp_path):
    with make_client(tmp_path) as client:
        sign_up(client)

        attack = "' OR '1'='1"
        log_in(client, username=attack, password=attack)
        page = client.get("/create_message", follow_redirects=False)
        assert page.status_code == 303  # still logged out

        # The real credentials still work.
        log_in(client)
        page = client.get("/create_message", follow_redirects=False)
        assert page.status_code == 200