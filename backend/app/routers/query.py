from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.services.query_service import answer_with_citations, retrieve_chunks

router = APIRouter(prefix="/query", tags=["query"])


class QueryRequest(BaseModel):
    question: str


class CitationOut(BaseModel):
    reference: int
    document_id: int
    filename: str
    page_start: int | None
    page_end: int | None
    excerpt: str


class QueryResponse(BaseModel):
    answer: str
    sources: list[str]
    citations: list[CitationOut]


@router.post("", response_model=QueryResponse)
def query(
    body: QueryRequest,
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Retrieve using the authenticated owner and resolve citations against that context.
    chunks = retrieve_chunks(db, user_id, body.question)
    answer, sources, _, citations = answer_with_citations(body.question, chunks)
    return QueryResponse(answer=answer, sources=sources, citations=citations)
