from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.chat import Conversation, ConversationMember, Message, ReadReceipt
from app.models.user import BlockedUser, User
from app.schemas.chat import ConversationCreate, MessageCreate, MessageEdit, MessageOut

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _current_user(token: str, db: Session) -> User:
    uid = decode_token(token)
    if not uid:
        raise HTTPException(status_code=401, detail="invalid token")
    user = db.get(User, uid)
    if not user:
        raise HTTPException(status_code=401, detail="user not found")
    return user


def _is_member(db: Session, conv_id: str, user_id: str) -> bool:
    return (
        db.query(ConversationMember)
        .filter(
            ConversationMember.conversation_id == conv_id,
            ConversationMember.user_id == user_id,
        )
        .first()
        is not None
    )


@router.post("", status_code=201)
def create_conversation(
    payload: ConversationCreate,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    if payload.is_group and not payload.name:
        raise HTTPException(status_code=400, detail="group requires name")
    # Truncate name to avoid DB constraint issues; also a defense-in-depth measure
    name = (payload.name[:128] if payload.name else None) if payload.name else None
    conv = Conversation(is_group=payload.is_group, name=name, created_by=me.id)
    db.add(conv)
    db.flush()
    db.add(ConversationMember(conversation_id=conv.id, user_id=me.id, role="admin"))
    for mid in payload.member_ids:
        if mid == me.id:
            continue
        # block check
        blocked = (
            db.query(BlockedUser)
            .filter((BlockedUser.blocker_id == me.id) & (BlockedUser.blocked_id == mid))
            .first()
        )
        if blocked:
            continue
        db.add(ConversationMember(conversation_id=conv.id, user_id=mid, role="member"))
    db.commit()
    db.refresh(conv)
    return {"id": conv.id, "is_group": conv.is_group, "name": conv.name}


@router.get("")
def list_conversations(
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    memberships = (
        db.query(ConversationMember).filter(ConversationMember.user_id == me.id).all()
    )
    ids = [m.conversation_id for m in memberships]
    convs = db.query(Conversation).filter(Conversation.id.in_(ids)).all() if ids else []
    return [{"id": c.id, "is_group": c.is_group, "name": c.name} for c in convs]


@router.post("/{conv_id}/members/{user_id}", status_code=204)
def add_member(
    conv_id: str,
    user_id: str,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    conv = db.get(Conversation, conv_id)
    if not conv or not conv.is_group:
        raise HTTPException(status_code=404, detail="group not found")
    if not _is_member(db, conv_id, me.id):
        raise HTTPException(status_code=403, detail="not a member")
    admin = (
        db.query(ConversationMember)
        .filter(
            ConversationMember.conversation_id == conv_id,
            ConversationMember.user_id == me.id,
            ConversationMember.role == "admin",
        )
        .first()
    )
    if not admin:
        raise HTTPException(status_code=403, detail="admin required")
    if _is_member(db, conv_id, user_id):
        return
    db.add(ConversationMember(conversation_id=conv_id, user_id=user_id, role="member"))
    db.commit()
    return


@router.delete("/{conv_id}/members/{user_id}", status_code=204)
def remove_member(
    conv_id: str,
    user_id: str,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    admin = (
        db.query(ConversationMember)
        .filter(
            ConversationMember.conversation_id == conv_id,
            ConversationMember.user_id == me.id,
            ConversationMember.role == "admin",
        )
        .first()
    )
    if not admin:
        raise HTTPException(status_code=403, detail="admin required")
    m = (
        db.query(ConversationMember)
        .filter(
            ConversationMember.conversation_id == conv_id,
            ConversationMember.user_id == user_id,
        )
        .first()
    )
    if m:
        db.delete(m)
        db.commit()


@router.post("/{conv_id}/messages", response_model=MessageOut, status_code=201)
def send_message(
    conv_id: str,
    payload: MessageCreate,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    if not _is_member(db, conv_id, me.id):
        raise HTTPException(status_code=403, detail="not a member")
    msg = Message(conversation_id=conv_id, sender_id=me.id, content=payload.content)
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return _to_out(msg, db)


@router.get("/{conv_id}/messages")
def list_messages(
    conv_id: str,
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(50, le=200),
    before: str | None = Query(None),
    token: str = Query(...),
):
    me = _current_user(token, db)
    if not _is_member(db, conv_id, me.id):
        raise HTTPException(status_code=403, detail="not a member")
    q = db.query(Message).filter(Message.conversation_id == conv_id)
    if before:
        anchor = db.get(Message, before)
        if anchor:
            q = q.filter(Message.created_at < anchor.created_at)
    msgs = q.order_by(Message.created_at.desc()).limit(limit).all()
    msgs.reverse()
    return [_to_out(m, db) for m in msgs]


@router.patch("/{conv_id}/messages/{msg_id}", response_model=MessageOut)
def edit_message(
    conv_id: str,
    msg_id: str,
    payload: MessageEdit,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    msg = db.get(Message, msg_id)
    if not msg or msg.conversation_id != conv_id:
        raise HTTPException(status_code=404, detail="message not found")
    if msg.sender_id != me.id:
        raise HTTPException(status_code=403, detail="not owner")
    if msg.deleted:
        raise HTTPException(status_code=400, detail="deleted message")
    msg.content = payload.content  # type: ignore
    msg.edited = True  # type: ignore
    msg.updated_at = datetime.now(UTC)  # type: ignore
    db.commit()
    db.refresh(msg)
    return _to_out(msg, db)


@router.delete("/{conv_id}/messages/{msg_id}", status_code=204)
def delete_message(
    conv_id: str,
    msg_id: str,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    msg = db.get(Message, msg_id)
    if not msg or msg.conversation_id != conv_id:
        raise HTTPException(status_code=404, detail="message not found")
    if msg.sender_id != me.id:
        raise HTTPException(status_code=403, detail="not owner")
    msg.deleted = True  # type: ignore
    db.commit()


@router.post("/{conv_id}/messages/{msg_id}/read", status_code=204)
def mark_read(
    conv_id: str,
    msg_id: str,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    if not _is_member(db, conv_id, me.id):
        raise HTTPException(status_code=403, detail="not a member")
    existing = (
        db.query(ReadReceipt)
        .filter(ReadReceipt.message_id == msg_id, ReadReceipt.user_id == me.id)
        .first()
    )
    if not existing:
        db.add(ReadReceipt(message_id=msg_id, user_id=me.id))
        db.commit()


def _to_out(msg: Message, db: Session) -> dict:
    """Convert a Message model to a response dict.

    Note: Deleted messages have content hidden from API responses.
    This prevents information leakage from soft-deleted content.
    """
    receipts = db.query(ReadReceipt).filter(ReadReceipt.message_id == msg.id).all()
    # Hide content for deleted messages - privacy/security best practice
    display_content = None if msg.deleted else msg.content
    return {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "sender_id": msg.sender_id,
        "content": display_content,
        "edited": msg.edited,
        "deleted": msg.deleted,
        "created_at": msg.created_at.isoformat() if msg.created_at else "",
        "read_by": [r.user_id for r in receipts],
    }
