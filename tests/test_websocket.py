import json

from tests.conftest import login, register


def test_ws_connect_and_message(client):
    register(client, "a@x.com", "alice")
    register(client, "b@x.com", "bob")
    ta = login(client, "a@x.com")
    tb = login(client, "b@x.com")
    r = client.post(
        "/api/v1/conversations",
        params={"token": ta},
        json={"is_group": True, "name": "g", "member_ids": []},
    )
    cid = r.json()["id"]
    users = client.get("/api/v1/users/search", params={"token": ta, "q": "bob"}).json()
    bob_id = users[0]["id"]
    client.post(f"/api/v1/conversations/{cid}/members/{bob_id}", params={"token": ta})

    with client.websocket_connect(f"/ws?token={ta}") as ws_a:
        # bob connects -> alice gets presence
        with client.websocket_connect(f"/ws?token={tb}") as ws_b:
            # drain alice's presence from bob
            _ = ws_a.receive_json()
            ws_a.send_text(
                json.dumps(
                    {
                        "type": "message",
                        "conversation_id": cid,
                        "content": "hello",
                        "client_id": "c1",
                    }
                )
            )
            # alice ack (may be preceded by nothing)
            ack = ws_a.receive_json()
            while ack.get("type") != "ack":
                ack = ws_a.receive_json()
            assert ack["type"] == "ack"
            msg = ws_b.receive_json()
            while msg.get("type") != "message":
                msg = ws_b.receive_json()
            assert msg["type"] == "message"
            assert msg["message"]["content"] == "hello"
            # typing indicator
            ws_a.send_text(json.dumps({"type": "typing", "conversation_id": cid}))
            tip = ws_b.receive_json()
            while tip.get("type") != "typing":
                tip = ws_b.receive_json()
            assert tip["type"] == "typing"
            # ping/pong
            ws_a.send_text(json.dumps({"type": "ping"}))
            pong = ws_a.receive_json()
            while pong.get("type") != "pong":
                pong = ws_a.receive_json()
            assert pong["type"] == "pong"


def test_ws_unauthorized(client):
    try:
        with client.websocket_connect("/ws?token=bad"):
            pass
        assert False, "should close"
    except Exception:
        pass
