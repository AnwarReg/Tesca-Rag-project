# Tesca RAG

A retrieval-augmented generation application for technical documentation and business knowledge. Users can upload machine manuals and ask questions about the information they contain. This project explores how to measure and improve retrieval quality, answer reliability, AI security, and deployment operations.

## Architecture

```mermaid
flowchart LR
    U[React dashboard] --> A[FastAPI]
    A --> C[Clerk authentication]
    A --> P[PDF extraction and chunking]
    P --> G[Gemini embeddings]
    G --> D[(PostgreSQL + pgvector)]
    P --> S[(S3 document storage)]
    A --> D
    D --> L[Gemini answer generation]
    L --> A
```

The current pipeline extracts PDF text, creates overlapping chunks, embeds them with Gemini, and stores the text and vectors in PostgreSQL. Questions retrieve five chunks scoped to the authenticated user's documents. The backend prompts Gemini with those passages and returns an answer and source filenames.

AWS infrastructure is defined using Terraform, with an EC2-backed ECS service, ECR, RDS, S3, and CloudWatch. Local development uses Docker Compose. The repository also defines a GitHub Actions backend deployment workflow.

## Local evaluation

The first evaluation uses four fictional training manuals and 36 labeled questions. The 24 development questions have been evaluated, with 12 reserved for a later final comparison.

- **Recall@5:** 100% of labeled evidence on 20 applicable development cases.
- **MRR@5:** 0.85.
- **Answer correctness:** 91.7% (22/24), using rubric-based assistant review.
- **Faithfulness:** 95.8% (23/24).
- **Abstention accuracy:** 94.7% (18/19 nonambiguous cases).

These measurements describe the synthetic corpus and one recorded model run. The key observed failure was mixing technical definitions across machine models even when the correct passage was retrieved.

See the [Phase 1 report](backend/evaluation/results/PHASE_1.md), [dataset methodology](backend/evaluation/DATASET.md), and [saved evaluation outputs](backend/evaluation/results/phase1-baseline.json).

## Run locally

Create a root `.env` with `GEMINI_API_KEY` set to your own key. Start Docker Desktop, then run from the repository root:

```powershell
docker compose up -d --build
```

The API is available on port 8000. Run the benchmark using the [evaluation instructions](backend/evaluation/RUNNER.md). The benchmark uses synthetic data and local pgvector, and calls the configured Gemini API for embeddings and answers.

## Roadmap

Follow the [improvement plan](IMPROVEMENT_PLAN.md) for staged work on preprocessing and citations, hybrid retrieval, question routing, AI security, and asynchronous ingestion. Each phase uses measured experiments to guide the retained implementation.
