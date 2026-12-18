"""Check that the current database-backed retrieval and listing isolate owners."""

from unittest.mock import patch
from uuid import uuid4

from app.database import SessionLocal, engine
from app.models import Chunk, Document
from app.routers.documents import list_documents
from app.services import gemini
from app.services.query_service import retrieve_chunks


def main():
    if engine.url.host not in {"db", "localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Isolation check requires a local database")

    owner_a = f"eval-{uuid4()}"
    owner_b = f"eval-{uuid4()}"
    embedding = [1.0] + [0.0] * (gemini.EMBED_DIM - 1)

    # Use identical vectors to make both owners' documents equally relevant.
    # Any missing owner filter would therefore expose the other document.
    with SessionLocal() as db:
        for owner, name in ((owner_a, "alice.pdf"), (owner_b, "bob.pdf")):
            document = Document(clerk_user_id=owner, filename=name, s3_key="")
            document.chunks = [Chunk(content=f"Private text from {name}", embedding=embedding)]
            db.add(document)
        db.flush()

        # Mock only the external embedding call. The real pgvector queries run
        # against PostgreSQL and closing the session rolls back the fixtures.
        with patch.object(gemini, "embed", return_value=[embedding]):
            for owner, expected in ((owner_a, "alice.pdf"), (owner_b, "bob.pdf")):
                chunks = retrieve_chunks(db, owner, "Private text")
                documents = list_documents(user_id=owner, db=db)
                assert [chunk.document.filename for chunk in chunks] == [expected]
                assert [document.filename for document in documents] == [expected]
                print(f"PASS: retrieval and listing expose only {expected}")


if __name__ == "__main__":
    main()
