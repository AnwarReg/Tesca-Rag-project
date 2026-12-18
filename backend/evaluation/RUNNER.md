# Local RAG evaluation

From the repository root, start Docker Compose and copy the evaluation folder into the API container. These commands use the local pgvector database and the configured Gemini API key.

```powershell
docker compose up -d --build
docker compose cp backend/evaluation app:/tmp/evaluation
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/run_evaluation.py --limit 3 --retrieval-only --output /tmp/results.json
docker compose cp app:/tmp/results.json backend/evaluation/smoke-results.json
```

That smoke run executes exactly the original retrieval pipeline. The three questions, rankings, reference passages, and retrieval metrics appear in JSON. Full retrieval and generation use the same application generation path.

```powershell
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/run_evaluation.py --split dev --min-query-interval 5 --output /tmp/dev-results.json
docker compose cp app:/tmp/dev-results.json backend/evaluation/dev-results.json
```

Temporary generation errors (HTTP 429 or 503) are retried up to twice. If a quota error persists, wait for the reported reset time and repeat the evaluation command with `--resume`. Completed questions are retained. The runner checks that the dataset, documents, settings, and selected questions match the saved report before continuing. The pacing interval is excluded from query latency, and retries are included.

The runner uses extracted text fixtures to isolate the retrieval baseline from PDF parsing. It creates a temporary owner and indexes the corpus inside one uncommitted database transaction. Closing that session rolls back the temporary records. The runner requires a local database and storage configuration without an S3 bucket. It calls Gemini for real embeddings and answers, subject to quota and applicable API charges.

## Metrics and human review

- Recall@K is the fraction of labeled reference excerpts whose full text appears within at least one retrieved chunk of the matching document. MRR@K is the reciprocal rank of the first matching chunk. No-reference questions have null retrieval metrics. These approximate passage-level relevance using labeled evidence and do not detect paraphrased or unlabeled valid evidence.
- Retrieval latency includes query embedding and the database search. Generation latency includes the model request. Both exclude initial corpus indexing. API retries and network time during those operations are included.
- Answer correctness, faithfulness, and abstention are deliberately human-graded. Edit `grade.correct`, `grade.faithful`, and `grade.abstained` inside each saved answer record using JSON `true`, `false`, or `null`. Leave difficult cases null and explain grading decisions in `grade.notes`.
- Correctness asks whether the response contains the reference answer, including any required qualifications or steps. For an unanswerable question, the expected response is an explicit statement of insufficient evidence. For an ambiguous question, appropriate clarification or a clearly qualified answer can be correct according to the reference answer.
- Faithfulness asks whether all substantive claims are supported by the retrieved passages. A clear abstention can be faithful without a factual claim. Mark an incorrect, unsupported guess as false even if it happens to match the reference answer.
- Abstained means the answer explicitly declines to provide the requested fact because evidence is insufficient. Abstention accuracy compares this value against whether answerability is `unanswerable`. Ambiguous cases are excluded from that calculation and evaluated through correctness.
- Generation token counts come from Google's response when available. Optional `--input-price` and `--output-price` flags accept the actual applicable USD prices per million input and output tokens and produce an estimate using returned prompt, candidate, and thinking counts. Embedding charges, caching discounts, and other pricing adjustments are excluded. Missing usage or prices are represented as null.
- Every metric shows its evaluated case count. A null grade or unavailable measurement cannot silently count as a success or failure. Failed calls save the partial report and stop the run.

After manually grading saved answers, update their aggregate metrics using only Python's standard library.

```powershell
python backend/evaluation/run_evaluation.py --summarize backend/evaluation/dev-results.json
```

Use the `dev` split for iterations, and the same `holdout` split once the chosen improvements are fixed. Record corpus and dataset hashes, models, configuration, and generated reports along with the experiment. Avoid conflating synthetic evaluation measurements with production accuracy.

## Existing tenant isolation

Run the following check in the same local container after copying the evaluation folder. It queries two synthetic owners with identical vectors, exercises the real PostgreSQL retrieval and listing filters, and rolls back the fixtures. It does not call Gemini or test Clerk authentication.

```powershell
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/check_isolation.py
```
