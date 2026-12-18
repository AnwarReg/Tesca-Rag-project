"""Run the RAG baseline against labeled documents, then grade saved answers."""

import argparse
import hashlib
import json
import uuid
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter, sleep
from types import SimpleNamespace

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


def generate_with_retry(answer_with_citations, question, ranked, context_mode):
    # Preserve the retrieved evidence while waiting out temporary provider errors.
    for attempt in range(3):
        try:
            return answer_with_citations(question, ranked, context_mode=context_mode)
        except Exception as error:
            code = getattr(error, "code", None)
            if attempt == 2 or code not in {429, 503}:
                raise
            delay = 60 if code == 429 else 5 * (attempt + 1)
            print(f"Gemini returned {code}; retrying in {delay}s", flush=True)
            sleep(delay)


def prepare_replay(replay_report, report, questions, fixtures):
    # Confirm that the saved passages belong to the exact corpus and retrieval settings being compared.
    for key in ("dataset_sha256", "split", "top_k", "embedding_model", "documents"):
        if replay_report[key] != report[key]:
            raise ValueError(f"Cannot reuse retrieval with a different {key}")
    if replay_report.get("chunk_strategy", "character") != report["chunk_strategy"]:
        raise ValueError("Cannot reuse retrieval from another chunk strategy")

    replay = {row["id"]: row for row in replay_report["results"] if row["error"] is None}
    corpus = {fixture["filename"]: {chunk.content for chunk in chunks} for fixture, chunks in fixtures}
    for question in questions:
        row = replay.get(question["id"])
        if row is None or row["question"] != question["question"]:
            raise ValueError("Cannot reuse retrieval without matching completed questions")
        for rank, passage in enumerate(row["ranked_passages"], 1):
            if passage["rank"] != rank or passage["content"] not in corpus.get(passage["filename"], set()):
                raise ValueError("Cannot reuse altered or out-of-order passages")
    return replay


def evaluate(args):
    # Delay application imports so grading an offline JSON report needs only Python.
    from app.config import settings
    from app.database import SessionLocal, engine
    from app.models import Chunk, Document
    from app.services import gemini
    from app.services.chunking import CHUNK_SIZE, CHUNK_OVERLAP, WORD_CHUNK_SIZE, WORD_CHUNK_OVERLAP, chunk_pages
    from app.services.query_service import TOP_K, retrieve_chunks, answer_with_citations

    if engine.url.host not in {"db", "localhost", "127.0.0.1", "::1"} or settings.s3_bucket:
        raise RuntimeError("Evaluation requires a local PostgreSQL database and no S3 bucket")

    dataset_path = args.dataset.resolve()
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    questions = [q for q in dataset["questions"] if args.split == "all" or q["split"] == args.split]
    if args.limit is not None:
        questions = questions[:args.limit]
    if not questions:
        raise ValueError("No questions selected")

    # Hash and segment the same corpus for every strategy. Extracted text fixtures have no page metadata.
    fixtures = []
    for fixture in dataset["documents"]:
        path = dataset_path.parent / fixture["filename"]
        raw = path.read_bytes()
        chunks = chunk_pages([(None, path.read_text(encoding="utf-8"))], args.chunk_strategy)
        fixtures.append(({"filename": fixture["filename"], "sha256": hashlib.sha256(raw).hexdigest(),
                          "chunk_count": len(chunks)}, chunks))
    contents = [chunk.content for _, chunks in fixtures for chunk in chunks]

    def lengths(values):
        return {"min": min(values), "max": max(values), "mean": sum(values) / len(values)} if values else None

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
        "chunk_strategy": args.chunk_strategy,
        "chunk_stats": {"count": len(contents), "characters": lengths([len(text) for text in contents]),
                        "words": lengths([len(text.split()) for text in contents])},
        "word_chunk_size": WORD_CHUNK_SIZE if args.chunk_strategy == "words" else None,
        "word_chunk_overlap": WORD_CHUNK_OVERLAP if args.chunk_strategy == "words" else None,
        "context_mode": args.context_mode,
        "embedding_model": gemini.EMBEDDING_MODEL,
        "generation_model": gemini.GENERATION_MODEL,
        "generation_prices_usd_per_million_tokens": {"input": args.input_price, "output": args.output_price},
        "documents": [fixture for fixture, _ in fixtures],
        "retrieval_replay_sha256": None,
        "results": [],
    }

    # Replay the exact retrieved passages to isolate prompt changes without new embedding requests.
    replay = None
    if args.reuse_retrieval:
        source = args.reuse_retrieval.read_bytes()
        replay_report = json.loads(source)
        report["retrieval_replay_sha256"] = hashlib.sha256(source).hexdigest()
        replay = prepare_replay(replay_report, report, questions, fixtures)

    # A quota failure should not force repeat requests for completed questions.
    if args.resume:
        previous = json.loads(args.output.read_text(encoding="utf-8"))
        for key in report.keys() - {"created_at", "results"}:
            if previous.get(key) != report[key]:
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
    with (SessionLocal() if replay is None else nullcontext()) as db:
        if replay is None:
            for fixture, chunks in fixtures:
                vectors = gemini.embed([chunk.content for chunk in chunks])
                document = Document(clerk_user_id=owner, filename=fixture["filename"], s3_key="")
                document.chunks = [Chunk(content=chunk.content, embedding=vector,
                                         page_start=chunk.page_start, page_end=chunk.page_end)
                                   for chunk, vector in zip(chunks, vectors, strict=True)]
                db.add(document)
            db.flush()
        report["index_seconds"] = perf_counter() - start if replay is None else None

        # Stable fixture identifiers are solely for citation mapping during replay.
        fixture_ids = {fixture["filename"]: index for index, (fixture, _) in enumerate(fixtures, 1)}

        for question in questions[len(report["results"]):]:
            print(f"Evaluating {question['id']}: {question['question']}", flush=True)
            row = {**question, "ranked_passages": [], "answer": None, "usage": {}, "citations": [],
                   "recall_at_k": None, "reciprocal_rank": None, "retrieval_seconds": None,
                   "generation_seconds": None, "query_seconds": None, "estimated_generation_usd": None,
                   "grade": {"correct": None, "faithful": None, "abstained": None,
                             "citation_supported": None, "notes": ""}, "error": None}
            start = perf_counter()
            try:
                # Reuse the API's actual search and generation on precisely the same context.
                if replay is None:
                    ranked = retrieve_chunks(db, owner, question["question"])
                    row["retrieval_seconds"] = perf_counter() - start
                else:
                    ranked = [SimpleNamespace(
                        document=SimpleNamespace(filename=p["filename"], id=fixture_ids[p["filename"]]),
                        document_id=fixture_ids[p["filename"]], content=p["content"],
                        page_start=p.get("page_start"), page_end=p.get("page_end"),
                    ) for p in replay[question["id"]]["ranked_passages"]]
                row["ranked_passages"] = [
                    {"rank": rank, "filename": chunk.document.filename, "content": chunk.content,
                     "page_start": chunk.page_start, "page_end": chunk.page_end}
                    for rank, chunk in enumerate(ranked, start=1)
                ]
                row["recall_at_k"], row["reciprocal_rank"] = evidence_scores(question["evidence"], row["ranked_passages"])
                if not args.retrieval_only:
                    generation_start = perf_counter()
                    row["answer"], row["sources"], row["usage"], row["citations"] = generate_with_retry(
                        answer_with_citations, question["question"], ranked, args.context_mode
                    )
                    row["generation_seconds"] = perf_counter() - generation_start
                    row["estimated_generation_usd"] = generation_cost(row["usage"], args.input_price, args.output_price)
                row["query_seconds"] = perf_counter() - start if replay is None else None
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
        "citation_accuracy": mean(row["grade"].get("citation_supported") for row in generated),
        "questions_with_citations": sum(bool(row.get("citations")) for row in generated),
        "citations_with_page_metadata": sum(citation.get("page_start") is not None
                                            for row in generated for citation in row.get("citations", [])),
        "retrieval_seconds": mean(row["retrieval_seconds"] for row in rows),
        "generation_seconds": mean(row["generation_seconds"] for row in rows),
        "query_seconds": mean(row["query_seconds"] for row in rows),
        "generation_total_tokens": mean(row["usage"].get("total_tokens") for row in generated),
        "estimated_generation_usd": mean(row["estimated_generation_usd"] for row in generated),
        "reported_generation_model_versions": sorted({row["usage"]["model_version"] for row in generated
                                                      if row["usage"].get("model_version")}),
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
    parser.add_argument("--chunk-strategy", choices=["character", "words", "section"], default="character")
    parser.add_argument("--context-mode", choices=["legacy", "attributed"], default="legacy")
    parser.add_argument("--reuse-retrieval", type=Path, help="Replay ranked evidence from a saved evaluation")
    parser.add_argument("--resume", action="store_true", help="Resume a partial report at --output")
    parser.add_argument("--min-query-interval", type=float, default=0, help="Minimum seconds between queries")
    parser.add_argument("--input-price", type=float, help="Generation input USD per million tokens")
    parser.add_argument("--output-price", type=float, help="Generation output USD per million tokens")
    parser.add_argument("--summarize", type=Path, help="Recompute a saved report after manual grading")
    args = parser.parse_args()

    if args.summarize:
        report = json.loads(args.summarize.read_text(encoding="utf-8"))
        for row in report["results"]:
            for name in ("correct", "faithful", "abstained", "citation_supported"):
                if row["grade"].get(name) is not None and type(row["grade"][name]) is not bool:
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
