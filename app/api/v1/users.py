from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import BlockedUser, User
from app.schemas.user import UserOut

router = APIRouter(prefix="/users", tags=["users"])


def _current_user(token: str, db: Session) -> User:
    uid = decode_token(token)
    if not uid:
        raise HTTPException(status_code=401, detail="invalid token")
    user = db.get(User, uid)
    if not user:
        raise HTTPException(status_code=401, detail="user not found")
    return user


@router.get("/me", response_model=UserOut)
def me(
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    return _current_user(token, db)


@router.get("/search", response_model=list[UserOut])
def search(
    q: str = Query(min_length=1),
    token: str = Query(...),
    db: Session = Depends(get_db),
):
    _current_user(token, db)
    # Sanitize search query to prevent potential log injection or abuse
    safe_q = q.replace("\n", " ").replace("\r", " ")[:64]
    return db.query(User).filter(User.username.ilike(f"%{safe_q}%")).limit(20).all()


@router.post("/block/{user_id}", status_code=204)
def block(
    user_id: str,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    me = _current_user(token, db)
    if me.id == user_id:
        raise HTTPException(status_code=400, detail="cannot block self")
    existing = (
        db.query(BlockedUser)
        .filter(BlockedUser.blocker_id == me.id, BlockedUser.blocked_id == user_id)
        .first()
    )
    if not existing:
        db.add(BlockedUser(blocker_id=me.id, blocked_id=user_id))
        db.commit()


@router.post("/report/{user_id}", status_code=204)
def report(
    user_id: str,
    reason: Annotated[str, Query(min_length=10, max_length=500)],
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(...),
):
    """Report a user for inappropriate behavior.

    The reason field is validated to be between 10-500 characters to prevent
    trivial or overly long reports that could cause denial of service.
    """
    from app.models.chat import Report

    me = _current_user(token, db)
    # Sanitize reason to prevent log injection
    safe_reason = reason.replace("\n", " ").replace("\r", " ").strip()
    if not safe_reason:
        raise HTTPException(
            status_code=400, detail="reason cannot be empty after sanitization"
        )
    db.add(Report(reporter_id=me.id, reported_id=user_id, reason=safe_reason))
    db.commit()
