"""Exercise a physical PDF citation with one real Gemini question locally."""

from uuid import uuid4

from app.config import settings
from app.database import SessionLocal, engine
from app.models import Document
from app.routers.query import QueryRequest, query
from app.services.document_service import process_document
from app.tests.check_citations import sample_pdf


def main():
    if engine.url.host not in {"db", "localhost", "127.0.0.1", "::1"} or settings.s3_bucket:
        raise RuntimeError("Live PDF citation check requires local PostgreSQL and no S3 bucket")

    owner = f"local-eval-{uuid4()}"
    with SessionLocal() as db:
        try:
            # This separate two-page fixture has known physical page numbers.
            # Use the actual ingestion and query paths, including live Gemini calls.
            process_document(db, owner, "citation-sample.pdf", sample_pdf())
            response = query(
                QueryRequest(question="What information is described on the second page?"),
                user_id=owner,
                db=db,
            )
            print(response.model_dump_json(indent=2))
            assert "inspection history" in response.answer.lower()
            assert any(c.filename == "citation-sample.pdf" and c.page_start == c.page_end == 2
                       for c in response.citations)
            print("PASS: live model answer cites physical PDF page 2")
        finally:
            # Ingestion commits its document, so clean up only the temporary owner.
            db.rollback()
            for document in db.query(Document).filter(Document.clerk_user_id == owner).all():
                db.delete(document)
            db.commit()


if __name__ == "__main__":
    main()
