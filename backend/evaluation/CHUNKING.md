# Chunking strategies

RAG retrieves chunks instead of whole documents. Chunk boundaries determine how much evidence a retrieved passage can supply and whether its context remains coherent. The following alternatives share one implementation for ingestion and evaluation in `app/services/chunking.py`.

## Strategies

- **Character** uses the original 1,000-character windows with a 150-character overlap. This preserves baseline ranking inputs exactly when extracted text is identical. Chunks can span physical pages, so known page ranges are retained.
- **Words** uses 170 whitespace-delimited words with a 25-word overlap to approximate a similar window size. Original text offsets preserve punctuation, layout whitespace, and page ranges. The word count approximates the desired window size. Gemini's model-specific subword token count can differ, especially for technical codes and numerical text.
- **Section** splits at numbered heading lines and physical page boundaries. The introductory title remains attached to the first section. Sections longer than 1,000 characters use the same overlapping windows as the baseline. A page without recognized headings is treated as one section and split when necessary. The heading pattern detects numbered labels ending in a period followed by whitespace. PDF extraction can change line boundaries, and unnumbered headings, bullets, or tables may be harder to detect reliably.

Actual page numbers enter the chunker through extracted PDF page metadata. The synthetic benchmark consists of extracted text fixtures and carries unknown page values. It can compare section structure and content retrieval while page provenance is checked separately using physical-page inputs.

The selected default for new PDF ingestion is section-aware chunking. The development benchmark found higher retrieval ranking quality and lower generation token usage with section-sized passages, with one additional relevance error in the combined answer run. Character and word-based strategies remain available for reproducible comparisons.

## Development corpus structural comparison

Before testing embeddings and generation, all four original fixture documents were chunked using each strategy. Only the 24 development questions supplied reference excerpts. The 12 holdout questions remain reserved.

- **Character** produced 12 chunks, with a median length of 1,000 characters and a range of 80–1,000. Indexed text was 1.13 times the original length, and all 34 reference excerpts were contained.
- **Words** produced 12 chunks, with a median length of 1,021.5 characters and a range of 21–1,103. Indexed text was 1.13 times the original length, and all 34 reference excerpts were contained.
- **Section** produced 20 chunks, with a median length of 441 characters and a range of 310–556. Indexed text was the same length as the original, and all 34 reference excerpts were contained.

The containment check compares whitespace-normalized reference excerpts against chunks from the expected file. Every labeled excerpt is contained in at least one chunk under each strategy. This indicates that later differences in retrieval are likely related to similarity rankings or the amount and relevance of surrounding context. The structural check does not measure retrieval recall or answer quality. Section chunking produces more candidates and narrower passages on these manuals, giving the top-five ranker a more selective search problem.

## Verification

Run the network-free chunking regression tests from the repository root with Python available:

```powershell
$env:PYTHONPATH = 'backend'
python -m unittest discover -s backend/evaluation -p test_chunking.py -v
```

The six checks cover baseline parity, physical page ranges including a blank page, section boundaries, fallback on unstructured pages, missing page metadata, and word-window overlap.
