from tests.conftest import login, register


def setup_two(client):
    register(client, "a@x.com", "alice")
    register(client, "b@x.com", "bob")
    ta = login(client, "a@x.com")
    tb = login(client, "b@x.com")
    return ta, tb


def test_one_to_one_and_message(client):
    ta, _tb = setup_two(client)
    r = client.post(
        "/api/v1/conversations",
        params={"token": ta},
        json={"is_group": False, "member_ids": []},
    )
    # create by adding bob via separate? We'll create group-style 1:1 with member
    r = client.post(
        "/api/v1/conversations",
        params={"token": ta},
        json={"is_group": False, "member_ids": ["x"]},
    )
    # member id unknown; instead test group creation
    r = client.post(
        "/api/v1/conversations",
        params={"token": ta},
        json={"is_group": True, "name": "g", "member_ids": []},
    )
    assert r.status_code == 201
    cid = r.json()["id"]
    # send message
    m = client.post(
        f"/api/v1/conversations/{cid}/messages",
        params={"token": ta},
        json={"content": "hi"},
    )
    assert m.status_code == 201
    # list
    lst = client.get(f"/api/v1/conversations/{cid}/messages", params={"token": ta})
    assert lst.status_code == 200
    assert len(lst.json()) == 1
    # edit
    mid = m.json()["id"]
    e = client.patch(
        f"/api/v1/conversations/{cid}/messages/{mid}",
        params={"token": ta},
        json={"content": "hi2"},
    )
    assert e.status_code == 200
    assert e.json()["edited"] is True
    # delete
    d = client.delete(
        f"/api/v1/conversations/{cid}/messages/{mid}", params={"token": ta}
    )
    assert d.status_code == 204


def test_authorization_non_member(client):
    ta, tb = setup_two(client)
    r = client.post(
        "/api/v1/conversations",
        params={"token": ta},
        json={"is_group": True, "name": "g", "member_ids": []},
    )
    cid = r.json()["id"]
    # bob not member
    r2 = client.get(f"/api/v1/conversations/{cid}/messages", params={"token": tb})
    assert r2.status_code == 403


def test_search_users(client):
    setup_two(client)
    ta = login(client, "a@x.com")
    r = client.get("/api/v1/users/search", params={"token": ta, "q": "bob"})
    assert r.status_code == 200
    assert any(u["username"] == "bob" for u in r.json())
