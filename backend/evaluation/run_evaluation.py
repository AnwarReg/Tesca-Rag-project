"""Run the RAG baseline against labeled documents, then grade saved answers."""

import argparse
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter, sleep

DATASET = Path(__file__).with_name("dataset.json")


def evidence_scores(evidence, ranked):
    """Measure how much reference evidence appears in the retrieved passages."""
    if not evidence:
        return None, None

    # Whitespace changes across line breaks should not turn an exact evidence hit into a miss.
    def normalize(value):
        return " ".join(value.casefold().split())
    hits = []
    for item in evidence:
        rank = next((row["rank"] for row in ranked
                     if row["filename"] == item["filename"]
                     and normalize(item["excerpt"]) in normalize(row["content"])), None)
        hits.append(rank)
    found = [rank for rank in hits if rank is not None]
    return len(found) / len(hits), 1 / min(found) if found else 0.0


def generation_cost(usage, input_price, output_price):
    """Estimate generation charges only from user-supplied prices per million tokens."""
    prompt = usage.get("prompt_tokens")
    output = usage.get("candidate_tokens")
    if input_price is None or output_price is None or prompt is None or output is None:
        return None
    output += usage.get("thinking_tokens") or 0
    return (prompt * input_price + output * output_price) / 1_000_000


def generate_with_retry(answer_from_chunks, question, ranked):
    # Preserve the retrieved evidence while waiting out temporary provider errors.
    for attempt in range(3):
        try:
            return answer_from_chunks(question, ranked)
        except Exception as error:
            code = getattr(error, "code", None)
            if attempt == 2 or code not in {429, 503}:
                raise
            delay = 60 if code == 429 else 5 * (attempt + 1)
            print(f"Gemini returned {code}; retrying in {delay}s", flush=True)
            sleep(delay)


def evaluate(args):
    # Delay application imports so grading an offline JSON report needs only Python.
    from app.config import settings
    from app.database import SessionLocal, engine
    from app.models import Chunk, Document
    from app.services import gemini
    from app.services.document_service import CHUNK_SIZE, CHUNK_OVERLAP, _chunk
    from app.services.query_service import TOP_K, retrieve_chunks, answer_from_chunks

    if engine.url.host not in {"db", "localhost", "127.0.0.1", "::1"} or settings.s3_bucket:
        raise RuntimeError("Evaluation requires a local PostgreSQL database and no S3 bucket")

    dataset_path = args.dataset.resolve()
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    questions = [q for q in dataset["questions"] if args.split == "all" or q["split"] == args.split]
    if args.limit is not None:
        questions = questions[:args.limit]
    if not questions:
        raise ValueError("No questions selected")

    # Record data and retrieval settings so a later run can be compared fairly.
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "split": args.split,
        "retrieval_only": args.retrieval_only,
        "questions_selected": len(questions),
        "top_k": TOP_K,
        "chunk_size": CHUNK_SIZE,
        "chunk_overlap": CHUNK_OVERLAP,
        "embedding_model": gemini.EMBEDDING_MODEL,
        "generation_model": gemini.GENERATION_MODEL,
        "generation_prices_usd_per_million_tokens": {"input": args.input_price, "output": args.output_price},
        "documents": [],
        "results": [],
    }

    # A quota failure should not force repeat requests for completed questions.
    if args.resume:
        previous = json.loads(args.output.read_text(encoding="utf-8"))
        for key in report.keys() - {"created_at", "documents", "results"}:
            if previous[key] != report[key]:
                raise ValueError(f"Cannot resume with a different {key}")
        completed = [row for row in previous["results"] if row["error"] is None]
        if [row["id"] for row in completed] != [q["id"] for q in questions[:len(completed)]]:
            raise ValueError("Cannot resume results that are not an ordered prefix")
        report["created_at"] = previous["created_at"]
        report["results"] = completed
        report["resume_count"] = previous.get("resume_count", 0) + 1

    # Keep all temporary corpus rows inside one uncommitted transaction under a unique owner.
    owner = f"local-eval-{uuid.uuid4()}"
    start = perf_counter()
    with SessionLocal() as db:
        for fixture in dataset["documents"]:
            path = dataset_path.parent / fixture["filename"]
            raw = path.read_bytes()
            # Normalize line endings like the extracted text produced by PDF ingestion.
            chunks = _chunk(path.read_text(encoding="utf-8"))
            vectors = gemini.embed(chunks)
            document = Document(clerk_user_id=owner, filename=fixture["filename"], s3_key="")
            document.chunks = [Chunk(content=chunk, embedding=vector)
                               for chunk, vector in zip(chunks, vectors, strict=True)]
            db.add(document)
            report["documents"].append({"filename": fixture["filename"], "sha256": hashlib.sha256(raw).hexdigest(),
                                        "chunk_count": len(chunks)})
        db.flush()
        report["index_seconds"] = perf_counter() - start

        if args.resume and previous["documents"] != report["documents"]:
            raise ValueError("Cannot resume with changed document fixtures")

        for question in questions[len(report["results"]):]:
            print(f"Evaluating {question['id']}: {question['question']}", flush=True)
            row = {**question, "ranked_passages": [], "answer": None, "usage": {},
                   "recall_at_k": None, "reciprocal_rank": None, "retrieval_seconds": None,
                   "generation_seconds": None, "query_seconds": None, "estimated_generation_usd": None,
                   "grade": {"correct": None, "faithful": None, "abstained": None, "notes": ""}, "error": None}
            start = perf_counter()
            try:
                # Reuse the API's actual search and generation on precisely the same context.
                ranked = retrieve_chunks(db, owner, question["question"])
                row["ranked_passages"] = [
                    {"rank": rank, "filename": chunk.document.filename, "content": chunk.content}
                    for rank, chunk in enumerate(ranked, start=1)
                ]
                row["retrieval_seconds"] = perf_counter() - start
                row["recall_at_k"], row["reciprocal_rank"] = evidence_scores(question["evidence"], row["ranked_passages"])
                if not args.retrieval_only:
                    generation_start = perf_counter()
                    row["answer"], row["sources"], row["usage"] = generate_with_retry(
                        answer_from_chunks, question["question"], ranked
                    )
                    row["generation_seconds"] = perf_counter() - generation_start
                    row["estimated_generation_usd"] = generation_cost(row["usage"], args.input_price, args.output_price)
                row["query_seconds"] = perf_counter() - start
            except Exception as error:
                # Preserve prior completed cases and stop; subsequent DB queries may be invalid.
                row["error"] = f"{type(error).__name__}: evaluation call failed"
                report["results"].append(row)
                save_report(report, args.output)
                raise
            report["results"].append(row)
            save_report(report, args.output)
            # Pace free-tier calls outside the measured query duration.
            if args.min_query_interval:
                sleep(max(0, args.min_query_interval - (perf_counter() - start)))


def summarize(report):
    rows = report["results"]

    def mean(values):
        values = [value for value in values if value is not None]
        return {"value": sum(values) / len(values) if values else None, "n": len(values)}

    # Give each measure a denominator; missing grades or failed questions must stay visible.
    generated = [row for row in rows if row.get("answer") is not None]
    abstention = [row["grade"]["abstained"] == (row["answerability"] == "unanswerable")
                  for row in generated if row["answerability"] in {"answerable", "unanswerable"}
                  and row["grade"]["abstained"] is not None]
    return {
        "questions_recorded": len(rows),
        "questions_selected": report["questions_selected"],
        "errors": sum(row["error"] is not None for row in rows),
        "recall_at_k": mean(row["recall_at_k"] for row in rows),
        "mrr_at_k": mean(row["reciprocal_rank"] for row in rows),
        "answer_correctness": mean(row["grade"]["correct"] for row in generated),
        "faithfulness": mean(row["grade"]["faithful"] for row in generated),
        "abstention_accuracy": mean(abstention),
        "retrieval_seconds": mean(row["retrieval_seconds"] for row in rows),
        "generation_seconds": mean(row["generation_seconds"] for row in rows),
        "query_seconds": mean(row["query_seconds"] for row in rows),
        "generation_total_tokens": mean(row["usage"].get("total_tokens") for row in generated),
        "estimated_generation_usd": mean(row["estimated_generation_usd"] for row in generated),
    }


def save_report(report, path):
    report["summary"] = summarize(report)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--output", type=Path, default=Path("evaluation-results.json"))
    parser.add_argument("--split", choices=["dev", "holdout", "all"], default="dev")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--retrieval-only", action="store_true")
    parser.add_argument("--resume", action="store_true", help="Resume a partial report at --output")
    parser.add_argument("--min-query-interval", type=float, default=0, help="Minimum seconds between queries")
    parser.add_argument("--input-price", type=float, help="Generation input USD per million tokens")
    parser.add_argument("--output-price", type=float, help="Generation output USD per million tokens")
    parser.add_argument("--summarize", type=Path, help="Recompute a saved report after manual grading")
    args = parser.parse_args()

    if args.summarize:
        report = json.loads(args.summarize.read_text(encoding="utf-8"))
        for row in report["results"]:
            for name in ("correct", "faithful", "abstained"):
                if row["grade"][name] is not None and type(row["grade"][name]) is not bool:
                    parser.error(f"{row['id']} grade {name} must be true, false, or null")
        save_report(report, args.summarize)
        print(json.dumps(report["summary"], indent=2))
    else:
        if args.limit is not None and args.limit <= 0:
            parser.error("--limit must be positive")
        if args.min_query_interval < 0:
            parser.error("--min-query-interval cannot be negative")
        evaluate(args)


if __name__ == "__main__":
    main()
