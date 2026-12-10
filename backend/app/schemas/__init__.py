from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- auth
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: str
    email: str
    created_at: datetime


# ---- documents
class DocumentOut(ORM):
    id: str
    filename: str
    file_type: str
    file_size: int
    page_count: int
    processing_status: str
    error_message: str | None = None
    doc_metadata: dict = Field(default_factory=dict)
    created_at: datetime


class ChunkOut(BaseModel):
    id: str
    chunk_index: int
    page_number: int
    section: str | None = None
    content: str


# ---- conversations / chat
class Citation(BaseModel):
    index: int
    document_id: str = ""
    document: str
    page: int
    content: str
    score: float = 0.0


class MessageOut(ORM):
    id: str
    role: str
    content: str
    citations: list[dict] = Field(default_factory=list)
    feedback: str | None = None
    created_at: datetime


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)


class ConversationOut(ORM):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut] = Field(default_factory=list)


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    query: str = Field(min_length=1, max_length=4000)
    document_ids: list[str] | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    answer: str
    citations: list[dict]
    iterations: int
    latency_ms: int


class FeedbackRequest(BaseModel):
    message_id: str
    rating: Literal["up", "down"]


# ---- evaluations
class EvaluationRunRequest(BaseModel):
    system: Literal["baseline", "multi_agent", "both"] = "both"
    limit: int | None = Field(default=None, ge=1, le=1000)
