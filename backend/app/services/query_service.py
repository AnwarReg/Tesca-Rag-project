from sqlalchemy.orm import Session

from app.models import Chunk, Document
from app.services import gemini

TOP_K = 5

PROMPT_TEMPLATE = """You are a technical documentation assistant for factory \
technicians. Answer the question using ONLY the context below. If the answer is \
not in the context, say you don't have enough information — do not guess.

Context:
{context}

Question: {question}
"""


def retrieve_chunks(db: Session, user_id: str, question: str) -> list[Chunk]:
    """Return the ranked evidence used by the API and retrieval evaluations."""
    query_embedding = gemini.embed([question])[0]

    # Apply document ownership before ranking so the results only contain the
    # caller's chunks, ordered from closest to furthest by cosine distance.
    return (
        db.query(Chunk)
        .join(Document)
        .filter(Document.clerk_user_id == user_id)
        .order_by(Chunk.embedding.cosine_distance(query_embedding))
        .limit(TOP_K)
        .all()
    )


def answer_question(
    db: Session, user_id: str, question: str
) -> tuple[str, list[str]]:
    """Retrieve the most relevant chunks for this user and have Gemini answer."""
    chunks = retrieve_chunks(db, user_id, question)
    answer, sources, _ = answer_from_chunks(question, chunks)
    return answer, sources


def answer_from_chunks(
    question: str, chunks: list[Chunk]
) -> tuple[str, list[str], dict[str, int | None]]:
    """Answer from the exact ranked context, including usage for evaluation."""
    if not chunks:
        return "I don't have any documents to answer from yet.", [], {}

    # Pass the ranked passages to Gemini in the same order used for evaluation.
    context = "\n\n".join(chunk.content for chunk in chunks)
    prompt = PROMPT_TEMPLATE.format(context=context, question=question)
    answer, usage = gemini.generate_with_usage(prompt)

    sources = sorted({chunk.document.filename for chunk in chunks})
    return answer, sources, usage
