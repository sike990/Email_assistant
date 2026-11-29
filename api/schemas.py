"""Pydantic request/response schemas (the API's public contract)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ActionItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    task: str | None = None
    deadline: str | None = None


class EmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sender: str
    name: str
    subject: str
    body: str
    received_at: datetime
    is_read: bool
    tags: list[str]
    action_item: ActionItem | None
    reply: str | None


class EmailList(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[EmailOut]


class EmailUpdate(BaseModel):
    is_read: bool


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    message: str


class AgentQuery(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


class AgentAnswer(BaseModel):
    answer: str
    emails_considered: int


class PromptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    key: str
    text: str


class PromptUpdate(BaseModel):
    text: str = Field(min_length=1)


class DraftCreate(BaseModel):
    recipient_name: str | None = None
    recipient_email: EmailStr
    subject: str = Field(min_length=1, max_length=998)
    body: str = Field(min_length=1)


class DraftGenerate(BaseModel):
    recipient_name: str | None = None
    recipient_email: EmailStr
    subject: str = Field(min_length=1, max_length=998)
    instruction: str = Field(min_length=1, max_length=4000)


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    recipient_name: str | None
    recipient_email: str
    subject: str
    body: str
    created_at: datetime


class GeneratedDraft(BaseModel):
    recipient_name: str | None
    recipient_email: str
    subject: str
    body: str


class BatchResult(BaseModel):
    processed: int
    failed: list[str]
