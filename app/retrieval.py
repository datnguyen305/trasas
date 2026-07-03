import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, DocumentChunk, MessageCitation


@dataclass(frozen=True)
class RetrievedSource:
    chunk_id: int
    document_id: int
    source_label: str
    page_number: int | None
    section_ref: str | None
    text: str


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "document",
    "doc",
    "file",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "about",
    "that",
    "the",
    "this",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
    "và",
    "của",
    "cho",
    "các",
    "có",
    "là",
    "trong",
    "về",
    "theo",
    "được",
    "nào",
    "gì",
}


def retrieve_sources(db: Session, question: str) -> list[RetrievedSource]:
    terms = tokenize(question)
    rows = db.execute(
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.status == "ready")
    ).all()

    scored: list[tuple[int, int, RetrievedSource]] = []
    for chunk, document in rows:
        score = score_chunk(terms, chunk, document)
        if score <= 0:
            continue
        source = RetrievedSource(
            chunk_id=chunk.id,
            document_id=document.id,
            source_label=document.title or document.filename,
            page_number=chunk.page_number,
            section_ref=chunk.section_ref,
            text=chunk.text,
        )
        scored.append((score, -len(chunk.text), source))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    if scored:
        return [source for _, _, source in scored[: settings.retrieval_top_k]]

    return [
        RetrievedSource(
            chunk_id=chunk.id,
            document_id=document.id,
            source_label=document.title or document.filename,
            page_number=chunk.page_number,
            section_ref=chunk.section_ref,
            text=chunk.text,
        )
        for chunk, document in rows[: settings.retrieval_top_k]
    ]


def tokenize(text: str) -> set[str]:
    terms = {term.lower() for term in re.findall(r"[\wÀ-ỹ]+", text, flags=re.UNICODE)}
    return {term for term in terms if len(term) > 1 and term not in STOPWORDS}


def score_chunk(terms: set[str], chunk: DocumentChunk, document: Document) -> int:
    if not terms:
        return 0
    haystack = " ".join(
        part
        for part in [
            chunk.text,
            chunk.section_ref or "",
            document.title or "",
            document.filename,
        ]
        if part
    ).lower()
    score = 0
    for term in terms:
        count = haystack.count(term)
        if count:
            score += 1 + min(count, 5)
    return score


def build_context(sources: list[RetrievedSource]) -> str:
    blocks: list[str] = []
    for index, source in enumerate(sources, start=1):
        location = []
        if source.page_number:
            location.append(f"page {source.page_number}")
        if source.section_ref:
            location.append(source.section_ref)
        location_text = f" ({', '.join(location)})" if location else ""
        blocks.append(f"[{index}] {source.source_label}{location_text}\n{source.text}")
    return "\n\n".join(blocks)


def citation_rows(message_id: int, sources: list[RetrievedSource]) -> list[MessageCitation]:
    return [
        MessageCitation(
            message_id=message_id,
            chunk_id=source.chunk_id,
            document_id=source.document_id,
            source_label=source.source_label,
            page_number=source.page_number,
            section_ref=source.section_ref,
            excerpt=source.text[:600],
        )
        for source in sources
    ]
