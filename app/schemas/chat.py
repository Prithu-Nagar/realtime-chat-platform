from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    is_group: bool = False
    name: str | None = None
    member_ids: list[str] = Field(default_factory=list)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class MessageEdit(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    sender_id: str
    content: str
    edited: bool
    deleted: bool
    created_at: str
    read_by: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}
