import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import relationship

from app.db.session import Base


def _uuid_col():
    return Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


class Conversation(Base):
    __tablename__ = "conversations"
    id = _uuid_col()
    is_group = Column(Boolean, default=False, nullable=False)
    name = Column(String(128), nullable=True)
    created_by = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    messages = relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan"
    )
    members = relationship(
        "ConversationMember",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )


class ConversationMember(Base):
    __tablename__ = "conversation_members"
    id = _uuid_col()
    conversation_id = Column(
        String(36), ForeignKey("conversations.id"), index=True, nullable=False
    )
    user_id = Column(String(36), index=True, nullable=False)
    role = Column(String(16), default="member", nullable=False)  # admin/member
    joined_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    conversation = relationship("Conversation", back_populates="members")


class Message(Base):
    __tablename__ = "messages"
    id = _uuid_col()
    conversation_id = Column(
        String(36), ForeignKey("conversations.id"), index=True, nullable=False
    )
    sender_id = Column(String(36), index=True, nullable=False)
    content = Column(Text, nullable=False)
    edited = Column(Boolean, default=False, nullable=False)
    deleted = Column(Boolean, default=False, nullable=False)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    conversation = relationship("Conversation", back_populates="messages")
    receipts = relationship(
        "ReadReceipt", back_populates="message", cascade="all, delete-orphan"
    )


class ReadReceipt(Base):
    __tablename__ = "read_receipts"
    id = _uuid_col()
    message_id = Column(
        String(36), ForeignKey("messages.id"), index=True, nullable=False
    )
    user_id = Column(String(36), index=True, nullable=False)
    read_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    message = relationship("Message", back_populates="receipts")


class Report(Base):
    __tablename__ = "reports"
    id = _uuid_col()
    reporter_id = Column(String(36), index=True, nullable=False)
    reported_id = Column(String(36), index=True, nullable=False)
    reason = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
