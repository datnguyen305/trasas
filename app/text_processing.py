import re
from dataclasses import dataclass


ARTICLE_RE = re.compile(r"(?im)^\s*(Điều|Article)\s+([0-9]+[a-zA-Z]?)\.?\s*(.*)$")
PAGE_MARK_RE = re.compile(r"\f+")


@dataclass(frozen=True)
class TextPage:
    number: int | None
    text: str


@dataclass(frozen=True)
class TextChunk:
    text: str
    page_number: int | None
    section_ref: str | None
    token_estimate: int


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_pages(text: str) -> list[TextPage]:
    parts = PAGE_MARK_RE.split(text)
    if len(parts) <= 1:
        return [TextPage(number=None, text=normalize_text(text))]
    pages: list[TextPage] = []
    for index, part in enumerate(parts, start=1):
        normalized = normalize_text(part)
        if normalized:
            pages.append(TextPage(number=index, text=normalized))
    return pages


def detect_section_ref(text: str) -> str | None:
    match = ARTICLE_RE.search(text)
    if not match:
        return None
    label = f"{match.group(1)} {match.group(2)}"
    title = match.group(3).strip()
    return f"{label}. {title}" if title else label


def chunk_text(text: str, max_chars: int, overlap_chars: int) -> list[TextChunk]:
    pages = split_pages(text)
    chunks: list[TextChunk] = []

    for page in pages:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", page.text) if p.strip()]
        current = ""
        for paragraph in paragraphs:
            candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
            if len(candidate) <= max_chars:
                current = candidate
                continue

            if current:
                chunks.append(_make_chunk(current, page.number))
                current = _overlap_tail(current, overlap_chars)

            if len(paragraph) > max_chars:
                for piece in _split_long_text(paragraph, max_chars, overlap_chars):
                    chunks.append(_make_chunk(piece, page.number))
                current = ""
            else:
                current = f"{current}\n\n{paragraph}".strip() if current else paragraph

        if current:
            chunks.append(_make_chunk(current, page.number))

    return chunks


def _make_chunk(text: str, page_number: int | None) -> TextChunk:
    normalized = normalize_text(text)
    return TextChunk(
        text=normalized,
        page_number=page_number,
        section_ref=detect_section_ref(normalized),
        token_estimate=max(1, len(normalized) // 4),
    )


def _overlap_tail(text: str, overlap_chars: int) -> str:
    if overlap_chars <= 0 or len(text) <= overlap_chars:
        return ""
    return text[-overlap_chars:].lstrip()


def _split_long_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        pieces.append(text[start:end].strip())
        if end == len(text):
            break
        start = max(end - overlap_chars, start + 1)
    return [piece for piece in pieces if piece]

