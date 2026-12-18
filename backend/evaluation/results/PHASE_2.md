# Phase 2 — Chunking and source attribution

## Objective

Phase 1 found every labeled evidence excerpt within the top five results, but Gemini sometimes mixed information from different machines. Phase 2 evaluates chunking and source attribution independently before selecting their combined configuration.

The benchmark uses the same 24 development questions, four fictional extracted-text manuals, embedding model, cosine ranking, and top five retrieval limit. The 12 holdout questions remain reserved.

## Experiment A — Chunking

### Hypothesis

Keeping coherent sections together makes embeddings more specific to their topics, bringing supporting evidence closer to the top of the ranking. Smaller sections also reduce the unrelated text sent to generation. A smaller unit can lose surrounding context or split instructions across pages, so retrieval quality must be measured.

### Method

- Character baseline — 1,000 characters and 150-character overlap.
- Word-based windows — 170 whitespace-separated words and 25-word overlap. Whitespace word counts provide a local proxy for token length.
- Section-aware — numbered headings split the document into coherent sections. Long sections use the original 1,000-character and 150-character overlapping windows. Physical PDF page boundaries are respected when available.

Each variant indexed the same corpus with real Gemini embeddings and executed the same 24 queries against local pgvector. The generation prompt and LLM were excluded from this retrieval-only comparison. Every reference excerpt remained intact in at least one chunk under all three strategies.

### Results

- **Character** — Recall@5 100%, MRR@5 0.850, evidence ranked first in 14/20 cases, 12 chunks (818 mean characters), 275 ms median and 274 ms mean retrieval latency.
- **Words** — Recall@5 100%, MRR@5 0.875, evidence ranked first in 16/20 cases, 12 chunks (817 mean characters), 274 ms median and 273 ms mean retrieval latency.
- **Sections** — Recall@5 100%, MRR@5 0.950, evidence ranked first in 18/20 cases, 20 chunks (434 mean characters), 269 ms median and 1,735 ms mean retrieval latency.

All metrics cover the development split. Recall and ranking metrics use the 20 evidence-labeled questions. Latency uses all 24.

Section-aware retrieval produced the highest MRR, improving by 0.10 over the independently repeated character baseline. The word strategy improved overall MRR slightly but pushed several error identifier and procedure questions to lower ranks. Section-aware retrieval also moved Q09's correct V300 evidence from rank one to rank two. No strategy lost labeled evidence in the top five.

The section run included one 35.47-second query, consistent with the existing 35-second embedding retry delay. Its median latency remained comparable to the alternatives. The mean should not be interpreted as an intrinsic latency cost of section chunking.

The section strategy produced 67% more vectors on this corpus. Each vector represented a shorter, more coherent passage. Storage, ingestion calls and retrieval behavior on larger documents remain separate trade-offs. The heading heuristic recognizes numbered lines and falls back to bounded character windows on unstructured pages. It may identify some numbered procedural steps as headings or miss headings that use other formats.

Complete reports: [character](phase2-character-retrieval.json), [words](phase2-words-retrieval.json), [sections](phase2-section-retrieval.json). See [chunking implementation notes](../CHUNKING.md) for structural checks and regression tests.

## Experiment B — Source attribution and citations

### Hypothesis

The generation model should distinguish otherwise similar passages more reliably when each one includes its source filename and physical page range. Numbered evidence references can also let the application resolve citations to the actual retrieved passages.

### Method

The generation comparison uses the exact five ranked passages saved in Phase 1 for every development question. Replay avoids new embeddings and changes only the prompt and required citation behavior. Run a fresh legacy control and the attributed prompt against those same passages. A third run uses the selected section-aware retrieval output with the attributed prompt to check the combined effect.

The legacy prompt concatenates plain chunks, while the attributed prompt includes a numbered reference, filename, page range, and passage text. The model emits reference IDs such as `[2]`. Application code resolves valid IDs against the current owner's ranked chunks, deduplicates repeated references, and discards out-of-range numeric references. Metadata in the API response comes from the database. The frontend shows the filename, page information, and expandable supporting passage. Semantic support still requires evaluation.

### Results with identical character chunks

- **Phase 1 historical baseline** — correctness 22/24 (91.7%), faithfulness 23/24 (95.8%), abstention 18/19 (94.7%), 969 mean reported generation tokens.
- **Phase 2 legacy control** — correctness 22/24 (91.7%), faithfulness 22/24 (91.7%), abstention 19/19 (100%), 1.153 seconds mean generation latency and 969 mean tokens.
- **Phase 2 attributed prompt** — correctness 24/24 (100%), faithfulness 24/24 (100%), abstention 19/19 (100%), cited evidence supports 20/20 applicable answers (100%), 1.136 seconds mean generation latency and 1,212 mean tokens.

Both Phase 2 generation reports use the exact same ranked evidence, so each has Recall@5 of 100% and MRR@5 of 0.85. The actual provider reported `gemini-3.5-flash-lite` in both runs despite the existing requested model alias. This is also the model identified by the Phase 1 quota response.

Q09 failed again in the legacy control: Gemini mentioned both definitions as conflicting information in the V300 manual. The attributed answer correctly described the label gap sensor and cited the V300 passages. Q27 also mixed V300 and V500 error definitions in the control and was resolved by labeled sources. Q29, which failed in Phase 1, was answered correctly by both Phase 2 prompts, showing that individual results can vary between calls with the same evidence.

Adding attribution raised mean generation token count by approximately 25%. Mean generation latency was comparable during this run, with no evidence of an intrinsic performance improvement from the prompt itself. Citation support was assessed on the 20 substantive answers; the four legitimate abstentions have no applicable citation grade. Grades are assistant rubric reviews with notes in the saved outputs.

Complete reports: [legacy control](phase2-legacy.json), [attributed character chunks](phase2-attributed.json).

### Combined result and default selection

The section-aware retrieval and attributed-prompt combination used the saved section-ranked passages with the same generation settings as the character-attributed comparison. The provider again reported `gemini-3.5-flash-lite`.

- Recall@5 100%, MRR@5 0.95.
- Correctness 23/24 (95.8%), faithfulness 24/24 (100%), abstention 19/19 (100%), and cited evidence support 20/20 (100%).
- Mean generation usage was 779 tokens per question, a **35.7% reduction** from the character-attributed run and 19.6% below the original Phase 1 baseline.
- Median generation latency was 0.678 seconds versus 0.692 for character-attributed. Mean generation latency was 1.580 seconds versus 1.136; a temporary 503 error was retried during the combined experiment. Generation timing includes retries and excludes deliberate quota pacing.

Q09 remained correct even though evidence for the V300 was ranked second. Q29 gave the correct V300 and V500 answers with citations, along with a correctly attributed but irrelevant N40 simulator option. Under the strict labeler-only answer rubric, this counts as an incorrect answer. Its cited facts were nevertheless supported. One test case accounts for the 4.2-percentage-point correctness difference between the two attributed modes.

The selected default for new PDF uploads is **section-aware, page-bounded chunking with attributed generation**. The decision prioritizes stronger ranking, reduced prompt length, page precision, and correct source attribution. The character-attributed mode achieved higher observed strict correctness on this small dataset, so both strategies remain available for reproducible comparisons. The choice is provisional pending the final holdout evaluation and larger real-document tests.

Complete report: [section-aware chunks with attribution](phase2-sections-attributed.json).

## PDF page provenance and compatibility

New PDF ingestion preserves physical 1-based page ranges on each chunk. The original joined-text character strategy can span pages. The section strategy preserves single-page citations. The application adds nullable `page_start` and `page_end` columns at startup to support existing PostgreSQL data. Existing chunks retain unknown page values until the original documents are reprocessed; the interface explicitly displays unavailable page information.

A local smoke test creates an actual two-page PDF, extracts its text and persists the resulting chunks, exercises page-specific and multi-page citation metadata, validates duplicate and invalid references, and confirms citation and retrieval isolation against a second synthetic owner. This uses mocked Gemini responses and real PostgreSQL. The original two document records and 216 existing chunks remained present after the idempotent schema upgrade.

The four benchmark manuals are already-extracted text fixtures with unknown page values. Generation evaluation therefore measures document and passage support, and the separate PDF smoke check verifies physical page metadata. No fictional page numbers were attached to fixture text.

An additional live Gemini smoke check used the same two-page PDF with the normal application query path. The question about the second page received the answer “the second page describes the inspection history [1]”, with the resolved citation `citation-sample.pdf`, page 2, and the actual extracted excerpt. This is a single physical-page end-to-end example.

## Verification and limitations

- Ten offline regression tests passed for chunking and evaluation replay. Both the PDF citation smoke check and the two-owner database isolation check passed against local PostgreSQL.
- The frontend TypeScript and Vite production build passed. The API started against the pre-existing schema and the original records were preserved.
- Every benchmark report contains all 24 development cases. The holdout questions remain unevaluated, and Phase 1 artifacts and dataset labels are unchanged.
- The new metadata and citation instructions were evaluated together as an attribution intervention. The experiment does not separately estimate the impact of filename labels, instructions about model distinction, or citation formatting.
- Generation grades reflect rubric-based assistant review of one response per question per mode. The control exposed individual response variation even with identical evidence. These synthetic observations require further evaluation before generalizing to real machinery.
- Cost remains unpriced in the reports because applicable billing rates were unverified. Returned token counts quantify the reduction in the amount of text processed by generation. AWS was not used.
- Existing stored chunks keep their prior text and unknown page metadata. Newly uploaded PDFs use the selected strategy. Existing PDFs require reprocessing to recover page-level citations and apply section boundaries.
