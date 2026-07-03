import hashlib
import base64
import os
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, DocumentChunk
from app.openai_service import OpenAIService
from app.text_processing import chunk_text, normalize_text

SUPPORTED_EXTENSIONS = {".doc", ".docx", ".pdf", ".txt"}


def discover_documents(roots: list[str]) -> list[Path]:
    files: list[Path] = []
    for root in roots:
        path = Path(root)
        if not path.exists():
            continue
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(path)
        elif path.is_dir():
            files.extend(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
    return sorted(files)


def import_all_documents(db: Session) -> tuple[int, int, int, list[Document]]:
    imported = skipped = failed = 0
    documents: list[Document] = []

    for path in discover_documents(settings.document_root_list):
        document, changed = upsert_document_record(db, path)
        documents.append(document)

        if not changed and document.status == "ready":
            skipped += 1
            continue

        try:
            import_document_content(db, document, path)
            imported += 1
        except Exception as exc:  # Store per-document failures for admin visibility.
            document.status = "failed"
            document.error_message = str(exc)
            db.commit()
            failed += 1

    return imported, skipped, failed, documents


def upsert_document_record(db: Session, path: Path) -> tuple[Document, bool]:
    checksum = sha256_file(path)
    source_path = str(path)
    document = db.scalar(select(Document).where(Document.source_path == source_path))
    changed = document is None or document.checksum != checksum

    if document is None:
        document = Document(
            filename=path.name,
            source_path=source_path,
            content_type=path.suffix.lower().lstrip("."),
            title=infer_title(path),
            checksum=checksum,
            status="pending",
            doc_metadata={"size_bytes": path.stat().st_size},
        )
        db.add(document)
    elif changed:
        document.filename = path.name
        document.content_type = path.suffix.lower().lstrip(".")
        document.title = infer_title(path)
        document.checksum = checksum
        document.status = "pending"
        document.error_message = None
        document.doc_metadata = {"size_bytes": path.stat().st_size}
    else:
        document.doc_metadata = {**(document.doc_metadata or {}), "size_bytes": path.stat().st_size}
        if path.name == "238637.pdf":
            document.title = "Luật Hải quan 2014 (54/2014/QH13)"

    db.commit()
    db.refresh(document)
    return document, changed


def import_document_content(db: Session, document: Document, path: Path) -> None:
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    db.commit()

    text, metadata = extract_text(path)
    chunks = chunk_text(text, settings.chunk_max_chars, settings.chunk_overlap_chars)
    if not chunks:
        raise ValueError("No text could be extracted from document")

    for index, chunk in enumerate(chunks):
        row = DocumentChunk(
            document_id=document.id,
            chunk_index=index,
            text=chunk.text,
            page_number=chunk.page_number,
            section_ref=chunk.section_ref,
            token_estimate=chunk.token_estimate,
        )
        db.add(row)

    document.status = "ready"
    document.error_message = None
    document.doc_metadata = {**document.doc_metadata, **metadata, "chunk_count": len(chunks)}
    db.commit()


def extract_text(path: Path) -> tuple[str, dict]:
    suffix = path.suffix.lower()
    if suffix in {".doc", ".docx"}:
        return extract_word_text(path), {"extractor": "libreoffice"}
    if suffix == ".pdf":
        text = extract_pdf_text(path)
        if text.strip():
            return text, {"extractor": "pdftotext"}
        if command_exists("ocrmypdf"):
            return extract_pdf_text_with_ocr(path), {"extractor": "ocrmypdf+pdftotext"}
        return extract_pdf_text_with_openai_vision(path), {"extractor": "openai-vision-ocr"}
    if suffix == ".txt":
        return path.read_text(encoding="utf-8", errors="ignore"), {"extractor": "plain-text"}
    raise ValueError(f"Unsupported document type: {suffix}")


def extract_word_text(path: Path) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        env = {
            **os.environ,
            "HOME": str(tmp_path / "home"),
            "XDG_RUNTIME_DIR": str(tmp_path / "runtime"),
        }
        (tmp_path / "home").mkdir()
        (tmp_path / "runtime").mkdir()
        result = subprocess.run(
            [
                "libreoffice",
                "--headless",
                "--convert-to",
                "txt:Text",
                "--outdir",
                str(tmp_path),
                str(path),
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        txt_files = list(tmp_path.glob("*.txt"))
        if result.returncode != 0 or not txt_files:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "LibreOffice conversion failed")
        return normalize_text(txt_files[0].read_text(encoding="utf-8", errors="ignore"))


def extract_pdf_text(path: Path) -> str:
    result = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "pdftotext failed")
    return normalize_text(result.stdout)


def extract_pdf_text_with_ocr(path: Path) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "ocr.pdf"
        result = subprocess.run(
            ["ocrmypdf", "--skip-text", "-l", "vie+eng", str(path), str(output)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "OCR failed")
        return extract_pdf_text(output)


def extract_pdf_text_with_openai_vision(path: Path) -> str:
    service = OpenAIService()
    page_count = get_pdf_page_count(path)
    pages: list[str] = []

    with tempfile.TemporaryDirectory() as tmp:
        output_prefix = Path(tmp) / "page"
        result = subprocess.run(
            ["pdftoppm", "-r", "180", "-png", str(path), str(output_prefix)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "pdftoppm failed")

        image_paths = sorted(Path(tmp).glob("page-*.png"))
        if page_count and len(image_paths) != page_count:
            raise RuntimeError(f"Expected {page_count} rendered pages, got {len(image_paths)}")

        for index, image_path in enumerate(image_paths, start=1):
            data_url = image_to_data_url(image_path)
            page_text = normalize_text(service.ocr_page_image(data_url, index))
            if page_text:
                pages.append(f"--- Page {index} ---\n{page_text}")

    if not pages:
        raise ValueError("OpenAI OCR returned no text")
    return "\f".join(pages)


def image_to_data_url(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def get_pdf_page_count(path: Path) -> int | None:
    result = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return None
    for line in result.stdout.splitlines():
        if line.startswith("Pages:"):
            return int(line.split(":", 1)[1].strip())
    return None


def command_exists(command: str) -> bool:
    result = subprocess.run(["which", command], capture_output=True, text=True, check=False)
    return result.returncode == 0


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def infer_title(path: Path) -> str:
    if path.name == "238637.pdf":
        return "Luật Hải quan 2014 (54/2014/QH13)"
    return path.stem.replace("_", " ")
