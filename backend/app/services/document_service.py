import uuid
from io import BytesIO

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.models import Chunk, Document
from app.services import gemini, storage
from app.services.chunking import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    DEFAULT_STRATEGY,
    baseline_chunk as _chunk,
    chunk_pages,
)


def _extract_pages(data: bytes) -> list[tuple[int, str]]:
    reader = PdfReader(BytesIO(data))
    # Keep physical PDF page numbers even when intervening pages are blank.
    return [(number, page.extract_text() or "") for number, page in enumerate(reader.pages, 1)]


def process_document(
    db: Session, user_id: str, filename: str, data: bytes, strategy: str = DEFAULT_STRATEGY
) -> Document:
    """Run the full ingest pipeline and persist the document with its chunks."""
    chunks = chunk_pages(_extract_pages(data), strategy)
    if not chunks:
        raise ValueError("No extractable text found in the document")

    embeddings = gemini.embed([chunk.content for chunk in chunks])

    s3_key = f"{user_id}/{uuid.uuid4()}/{filename}"
    storage.upload(s3_key, data)

    document = Document(clerk_user_id=user_id, filename=filename, s3_key=s3_key)
    document.chunks = [
        Chunk(
            content=chunk.content,
            embedding=embedding,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
        )
        for chunk, embedding in zip(chunks, embeddings, strict=True)
    ]
    db.add(document)
    db.commit()
    db.refresh(document)
    return document
