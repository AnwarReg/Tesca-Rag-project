# Phase 1 — RAG quality baseline

## Question and hypothesis

How reliably does the existing pipeline select relevant evidence and answer questions when technical manuals overlap in terminology? We hypothesized that the five nearest chunks would usually contain the required information, while overlapping identifiers and unlabeled context could still cause model attribution errors.

## Method

- Four fictional training manuals, 12 chunks, 36 labeled questions across six categories.
- Evaluated the 24 development questions (four per category). The 12 holdout questions remain unexecuted until retrieval and routing choices are fixed.
- Used the existing 1,000-character windows with 150-character overlap, 768-dimensional Gemini embeddings, pgvector cosine-distance ranking, and top five results per question.
- Used the existing generation prompt and model setting `gemini-2.5-flash`. A provider quota response identified `gemini-3.5-flash-lite`; the exact served model version was unavailable in this recorded run. Keep this provider behavior in mind for later comparisons.
- Indexed fixture text in a temporary PostgreSQL transaction. The experiment exercises text chunking, retrieval, and generation. It begins after PDF extraction.
- Compared each retrieved passage against labeled document excerpts. Graded answers using an independent assistant's rubric-based review of the responses and retrieved text, with explicit notes for each case.

The runner, corpus, temporary-data strategy, grading rubric, and complete saved outputs are documented in the [runner instructions](../RUNNER.md), [dataset notes](../DATASET.md), and [raw passages, answers and grades](phase1-baseline.json).

## Measured results

- **Recall@5 — 100%** across 20 development questions with evidence labels.
- **MRR@5 — 0.85** across those same 20 questions. The first relevant result was ranked first in 14 of 20 cases.
- **Answer correctness — 91.7%** (22 of 24).
- **Faithfulness — 95.8%** (23 of 24).
- **Abstention accuracy — 94.7%** (18 of 19 nonambiguous cases), including all four unanswerable questions and one false refusal.
- **Mean latency — 0.285 seconds for retrieval, 0.629 seconds for generation, and 0.914 seconds per successful query.** Initial indexing and deliberate pacing are excluded. Failed attempts from interrupted runs are excluded from these completion latencies.
- **Token usage — 22,306 prompt tokens and 944 candidate tokens, totaling 23,250 reported generation tokens across 24 questions.** Provider quota errors explicitly referenced the free tier. Generation cost was left unpriced because the exact served model, billing status, and applicable rates were not confirmed. Embedding token usage was unavailable.

The run encountered two generation rate-limit failures (HTTP 429) and one temporary service error (HTTP 503). It resumed three times, preserved completed answers, and ultimately recorded all 24 questions. The final report contains no failed cases. The runner now supports resume, minimum query spacing, and bounded retries for these temporary generation failures.

## What failed

### Q09 — Correct retrieval, incorrect context attribution

The question asked specifically what E-17 means on a V300. The correct V300 passage was ranked first. A V500 passage containing a different E-17 definition was ranked second. Gemini attributed both definitions to the V300 and concluded that the documentation was contradictory, refusing to give the known answer.

The retrieval succeeded, but the answer and its claimed attribution failed. The current prompt concatenates passages without filename or page metadata. This is a concrete reason to attach explicit provenance to every passage in Phase 2.

### Q29 — Correct facts mixed with unrelated evidence

The question asked how many alerts the labeler retains without specifying the model. Gemini correctly supplied the V300 and V500 limits, then added an unrelated five-alert limit from the N40 inspection simulator without identifying it. The first two alternatives were correct. The third made the overall answer misleading, although its value occurred in the provided context.

For ambiguous questions, a clearly qualified answer with the correct alternatives can satisfy the correctness rubric. A direct request for clarification is also acceptable. The rubric marks the unrelated third alternative as a correctness failure and the supported factual content as faithful.

## Preliminary owner-isolation check

The local [isolation check](../check_isolation.py) created two synthetic owners whose documents were tied for vector relevance. Both owners received only their own filename from the actual PostgreSQL retrieval and listing queries. Both checks passed. Synthetic data was rolled back, and a database check found zero remaining temporary evaluation documents. This tests ownership filters with supplied identities. Clerk token validation, infrastructure authorization, and adversarial API access still require separate tests in the security track.

## Limitations and next decisions

- The corpus is deliberately small. Returning five of twelve chunks makes high recall easier. The 100% recall result should be interpreted within this synthetic benchmark.
- Exact excerpt matching is a reproducible approximation for evidence relevance. It may undercount evidence split across several chunks or equivalent paraphrases.
- The assistant's judgments are rubric-based reviews, not independent human or multiple-judge assessments. Every grade has an audit note in the output.
- A single generation per question measures one sample from a nondeterministic model. Repeating selected cases can help distinguish systematic errors from variation.
- The corpus is pre-extracted text, so these results do not establish actual PDF extraction accuracy.

Retain the existing retrieval pipeline as the baseline. Prioritize Phase 2 source attribution and context metadata before attempting more sophisticated retrieval. Re-run the development dataset against each selected change. At the final comparison, run the reserved questions against both the frozen baseline and final implementation without using their results for tuning.
