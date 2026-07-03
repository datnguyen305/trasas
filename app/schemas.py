from datetime import datetime

from pydantic import BaseModel, Field


class DocumentOut(BaseModel):
    id: int
    filename: str
    source_path: str
    content_type: str
    title: str | None
    checksum: str
    status: str
    error_message: str | None
    doc_metadata: dict
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ImportResponse(BaseModel):
    imported: int
    skipped: int
    failed: int
    documents: list[DocumentOut]


class ConversationCreate(BaseModel):
    title: str | None = None
    metadata: dict = Field(default_factory=dict)


class ConversationOut(BaseModel):
    id: int
    title: str | None
    doc_metadata: dict
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CitationOut(BaseModel):
    document_id: int | None
    chunk_id: int | None
    source_label: str
    page_number: int | None
    section_ref: str | None
    excerpt: str

    model_config = {"from_attributes": True}


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    created_at: datetime
    citations: list[CitationOut] = []

    model_config = {"from_attributes": True}


class ConversationDetail(BaseModel):
    conversation: ConversationOut
    messages: list[MessageOut]


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    conversation_id: int | None = None


class ChatResponse(BaseModel):
    conversation_id: int
    answer: str
    citations: list[CitationOut]

