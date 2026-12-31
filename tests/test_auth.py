from tests.conftest import login, register


def test_register_and_login(client):
    r = register(client, "a@x.com", "alice")
    assert r.status_code == 201
    token = login(client, "a@x.com")
    assert token
    me = client.get("/api/v1/users/me", params={"token": token})
    assert me.status_code == 200
    assert me.json()["username"] == "alice"


def test_duplicate_register(client):
    register(client, "a@x.com", "alice")
    r = register(client, "a@x.com", "alice2")
    assert r.status_code == 400


def test_login_invalid(client):
    register(client, "a@x.com", "alice")
    r = client.post(
        "/api/v1/auth/login", json={"email": "a@x.com", "password": "wrong"}
    )
    assert r.status_code == 401
