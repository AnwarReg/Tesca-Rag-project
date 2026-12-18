from pathlib import Path

from app.database import SessionLocal
from app.models import Chunk, Document
from app.services import gemini
from app.services.document_service import _chunk
from app.services.query_service import retrieve_chunks

MANUAL = Path(__file__).with_name("vela-v300-manual.txt")
EVAL_USER = "local-eval-vela-v300"

# Label the expected evidence before running search. None marks an unanswerable case.
CASES = (
    (
        "Does a completed job stay in history after switching profiles?",
        "A completed job remains in history when the operator switches profiles.",
    ),
    ("What does alert E-17 mean?", "the label gap sensor could not detect the next label"),
    ("What is the V300's operating voltage?", None),
)


if __name__ == "__main__":
    # Start with extracted text and exercise the same chunking and embeddings as ingestion.
    chunks = _chunk(MANUAL.read_text(encoding="utf-8"))
    vectors = gemini.embed(chunks)

    # Flush inside an uncommitted session so search can see the fixture and closing
    # the session removes it. The temporary rows never appear in the dashboard.
    with SessionLocal() as db:
        document = Document(clerk_user_id=EVAL_USER, filename=MANUAL.name, s3_key="")
        document.chunks = [
            Chunk(content=chunk, embedding=vector)
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        db.add(document)
        db.flush()
        print(f"Indexed {len(chunks)} chunks from {MANUAL.name}.")

        # Print the full ranked passages so a reader can inspect even irrelevant hits.
        for question, expected_evidence in CASES:
            print(f"\nQuestion: {question}")
            print(f"Expected evidence: {expected_evidence or 'No supporting passage'}")
            for rank, result in enumerate(retrieve_chunks(db, EVAL_USER, question), start=1):
                print(f"\nRank {rank}\n{result.content}")
