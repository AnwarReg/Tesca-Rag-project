"""Local PDF-to-citation smoke check using PostgreSQL and a mocked Gemini client."""

from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import settings
from app.database import SessionLocal, engine
from app.models import Chunk, Document
from app.routers.query import QueryRequest, query
from app.services import gemini
from app.services.document_service import process_document


def sample_pdf() -> bytes:
    writer = PdfWriter()
    # Draw genuine selectable text on each PDF page without fixture dependencies.
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    for content in ("First page: green status indicator.", "Second page: inspection history."):
        page = writer.add_blank_page(width=300, height=200)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
        })
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 10 100 Td ({content}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def check():
    if engine.url.host not in {"db", "localhost", "127.0.0.1", "::1"} or settings.s3_bucket:
        raise RuntimeError("Citation smoke check requires local PostgreSQL and no S3 bucket")

    owner = f"eval-{uuid4()}"
    other_owner = f"eval-{uuid4()}"
    vector = [1.0] + [0.0] * (gemini.EMBED_DIM - 1)

    # Exercise actual PDF extraction and persistence with two chunk strategies.
    with SessionLocal() as db, patch.object(gemini, "embed", side_effect=lambda texts: [vector] * len(texts)):
        try:
            split = process_document(db, owner, "page-sections.pdf", sample_pdf(), strategy="section")
            assert [(chunk.page_start, chunk.page_end) for chunk in split.chunks] == [(1, 1), (2, 2)]
            assert "First page" in split.chunks[0].content
            assert "Second page" in split.chunks[1].content

            spanning = process_document(db, owner, "page-range.pdf", sample_pdf(), strategy="character")
            assert [(chunk.page_start, chunk.page_end) for chunk in spanning.chunks] == [(1, 2)]

            # Existing chunks without page metadata remain readable; equal vectors
            # also exercise tenant filtering when the other owner is equally relevant.
            for user, filename in ((owner, "legacy.pdf"), (other_owner, "private.pdf")):
                doc = Document(clerk_user_id=user, filename=filename, s3_key="")
                doc.chunks = [Chunk(content=filename, embedding=vector)]
                db.add(doc)
            db.commit()

            def generate(prompt):
                assert "private.pdf" not in prompt
                assert '"page_start": null' in prompt
                return "Evidence [1] [2] [3] [4] [1] [99].", {}

            # Exercise the API's normal response path, including reference validation.
            with patch.object(gemini, "generate_with_usage", side_effect=generate):
                result = query(QueryRequest(question="What do the manuals say?"), user_id=owner, db=db)
            assert len(result.citations) == 4
            assert "[99]" not in result.answer
            assert "private.pdf" not in result.sources
            assert {(c.filename, c.page_start, c.page_end) for c in result.citations} == {
                ("page-sections.pdf", 1, 1),
                ("page-sections.pdf", 2, 2),
                ("page-range.pdf", 1, 2),
                ("legacy.pdf", None, None),
            }
            print("PASS: PDF pages, page ranges, unknown legacy pages, citation IDs and tenant isolation")
        finally:
            # Ingestion commits its documents, so explicitly remove only these test owners.
            db.rollback()
            for doc in db.query(Document).filter(Document.clerk_user_id.in_([owner, other_owner])).all():
                db.delete(doc)
            db.commit()


if __name__ == "__main__":
    check()
