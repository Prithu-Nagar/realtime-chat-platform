import json

from fastapi import WebSocket


class ConnectionManager:
    """In-process WebSocket connection registry + broadcast helpers.

    For multi-process deployments this should be backed by Redis Pub/Sub.
    """

    def __init__(self) -> None:
        self.active: dict[str, set[WebSocket]] = {}  # user_id -> set of sockets
        self.socket_user: dict[int, str] = {}  # id(ws) -> user_id

    async def connect(self, user_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.active.setdefault(user_id, set()).add(ws)
        self.socket_user[id(ws)] = user_id

    def disconnect(self, ws: WebSocket) -> str | None:
        uid = self.socket_user.pop(id(ws), None)
        if uid and uid in self.active:
            self.active[uid].discard(ws)
            if not self.active[uid]:
                del self.active[uid]
        return uid

    async def send_to_user(self, user_id: str, payload: dict) -> None:
        for ws in list(self.active.get(user_id, ())):
            try:
                await ws.send_text(json.dumps(payload))
            except Exception:
                self.disconnect(ws)

    async def broadcast(self, payload: dict, exclude: str | None = None) -> None:
        for uid, sockets in list(self.active.items()):
            if uid == exclude:
                continue
            for ws in list(sockets):
                try:
                    await ws.send_text(json.dumps(payload))
                except Exception:
                    self.disconnect(ws)

    def is_online(self, user_id: str) -> bool:
        return user_id in self.active and len(self.active[user_id]) > 0

    def online_users(self) -> list[str]:
        return list(self.active.keys())


manager = ConnectionManager()
