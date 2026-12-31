import json
from datetime import UTC
from typing import cast

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.security import decode_token
from app.db.session import SessionLocal
from app.models.chat import ConversationMember, Message, ReadReceipt
from app.models.user import User
from app.services.connection_manager import manager

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, token: str = Query(...)):
    uid = decode_token(token)
    if not uid:
        await ws.close(code=4401)
        return
    db = SessionLocal()
    try:
        user = db.get(User, uid)
        if not user:
            await ws.close(code=4401)
            return
        await manager.connect(uid, ws)
        user.is_online = True  # type: ignore
        db.commit()
        await manager.broadcast(
            {"type": "presence", "user_id": uid, "status": "online"}, exclude=uid
        )
        try:
            while True:
                raw = await ws.receive_text()
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    await ws.send_text(
                        json.dumps({"type": "error", "detail": "invalid json"})
                    )
                    continue
                etype = data.get("type")
                if etype == "typing":
                    conv_id = data.get("conversation_id")
                    await manager.broadcast(
                        {"type": "typing", "conversation_id": conv_id, "user_id": uid},
                        exclude=uid,
                    )
                elif etype == "message":
                    conv_id = data.get("conversation_id")
                    content = (data.get("content") or "").strip()
                    client_id = data.get("client_id")
                    if not conv_id or not content:
                        await ws.send_text(
                            json.dumps({"type": "error", "detail": "missing fields"})
                        )
                        continue
                    member = (
                        db.query(ConversationMember)
                        .filter(
                            ConversationMember.conversation_id == conv_id,
                            ConversationMember.user_id == uid,
                        )
                        .first()
                    )
                    if not member:
                        await ws.send_text(
                            json.dumps({"type": "error", "detail": "not a member"})
                        )
                        continue
                    msg = Message(
                        conversation_id=conv_id, sender_id=uid, content=content
                    )
                    db.add(msg)
                    db.commit()
                    db.refresh(msg)
                    payload = {
                        "type": "message",
                        "client_id": client_id,
                        "message": {
                            "id": msg.id,
                            "conversation_id": conv_id,
                            "sender_id": uid,
                            "content": content,
                            "created_at": msg.created_at.isoformat(),
                        },
                    }
                    await ws.send_text(
                        json.dumps(
                            {
                                "type": "ack",
                                "client_id": client_id,
                                "message_id": msg.id,
                            }
                        )
                    )
                    members = (
                        db.query(ConversationMember)
                        .filter(ConversationMember.conversation_id == conv_id)
                        .all()
                    )
                    for m in members:
                        if m.user_id != uid:
                            await manager.send_to_user(  # type: ignore
                                cast(str, m.user_id), payload
                            )
                elif etype == "read":
                    msg_id = data.get("message_id")
                    existing = (
                        db.query(ReadReceipt)
                        .filter(
                            ReadReceipt.message_id == msg_id, ReadReceipt.user_id == uid
                        )
                        .first()
                    )
                    if not existing:
                        db.add(ReadReceipt(message_id=msg_id, user_id=uid))
                        db.commit()
                    await manager.broadcast(
                        {"type": "read", "message_id": msg_id, "user_id": uid}
                    )
                elif etype == "ping":
                    await ws.send_text(json.dumps({"type": "pong"}))
                else:
                    await ws.send_text(
                        json.dumps({"type": "error", "detail": "unknown type"})
                    )
        except WebSocketDisconnect:
            pass
        finally:
            manager.disconnect(ws)
            user.is_online = False  # type: ignore
            from datetime import datetime

            user.last_seen = datetime.now(UTC)  # type: ignore
            db.commit()
            await manager.broadcast(
                {"type": "presence", "user_id": uid, "status": "offline"}
            )
    finally:
        db.close()
