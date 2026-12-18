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

## Phase 2 controlled experiments

Run retrieval-only comparisons with the same 24 development questions, top-K and embeddings while changing only chunking. The `character` strategy reproduces the original 1,000-character windows and 150-character overlap. `words` uses whitespace-separated lexical words as a token-length proxy (170 words, 25 overlap). `section` preserves numbered headings and splits long sections with bounded character windows. Reports record the strategy, chunk counts, character and word lengths, and recall and MRR.

```powershell
docker compose cp backend/evaluation app:/tmp/evaluation
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/run_evaluation.py --split dev --retrieval-only --chunk-strategy character --output /tmp/phase2-character.json
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/run_evaluation.py --split dev --retrieval-only --chunk-strategy words --output /tmp/phase2-words.json
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/run_evaluation.py --split dev --retrieval-only --chunk-strategy section --output /tmp/phase2-section.json
```

For source attribution, replay the exact Phase 1 ranked passages under the two context modes. The legacy mode reproduces the original prompt. The attributed mode attaches filename and available page provenance to each passage and asks the model to cite the corresponding reference. Replay validates dataset, retrieval settings, corpus hashes, and saved passages and skips indexing and query embedding. Retrieval and end-to-end latency are null because those calls were omitted. Use a minimum five-second query interval for generation when using the free-tier provider, and resume if quota or temporary provider faults interrupt either run.

```powershell
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/run_evaluation.py --split dev --chunk-strategy character --context-mode legacy --reuse-retrieval /tmp/evaluation/results/phase1-baseline.json --output /tmp/phase2-legacy.json --min-query-interval 5
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/run_evaluation.py --split dev --chunk-strategy character --context-mode attributed --reuse-retrieval /tmp/evaluation/results/phase1-baseline.json --output /tmp/phase2-attributed.json --min-query-interval 5
```

The selected section-based configuration can be compared by replaying the section retrieval report with the same attributed prompt.

```powershell
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/run_evaluation.py --split dev --chunk-strategy section --context-mode attributed --reuse-retrieval /tmp/phase2-section.json --output /tmp/phase2-sections-attributed.json --min-query-interval 5
```

Copy the reports back to separate local paths using `docker compose cp app:/tmp/<report>.json backend/evaluation/results/<report>.json`. Do not overwrite Phase 1.

The attributed-mode response records resolved citations, including source filename, reference, excerpt, and page bounds when known. The text-only dataset has no authoritative pages, so page bounds are null. Grade `grade.citation_supported` as true only when cited excerpts support the substantive factual claims and are attached to the correct sources. Missing citations for factual attributed answers count as false. Leave pure abstentions and legacy-mode answers null. The summary reports citation accuracy with its applicable-case denominator, questions with citations, and citations with page metadata. Validate page numbers separately using actual multipage PDF ingestion and citation resolution, since the text benchmark cannot measure page-level accuracy. When available, the model version returned by Gemini is recorded alongside token usage.

The following two checks use an in-memory two-page PDF and local PostgreSQL. The first uses mocked Gemini responses for deterministic assertions. The second makes live Gemini embedding and generation calls to verify that the normal query path can cite the second physical page.

```powershell
docker compose exec app python -m app.tests.check_citations
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/check_live_pdf_citation.py
```

## Existing tenant isolation

Run the following check in the same local container after copying the evaluation folder. It queries two synthetic owners with identical vectors, exercises the real PostgreSQL retrieval and listing filters, and rolls back the fixtures. It does not call Gemini or test Clerk authentication.

```powershell
docker compose exec -e PYTHONPATH=/app app python /tmp/evaluation/check_isolation.py
```
