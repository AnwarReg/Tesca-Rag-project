# Synthetic evaluation dataset

The four text manuals are original fictional material written for this repository. They describe classroom simulators and contain no actual customer or industrial operating data. The corpus represents text after PDF extraction, so it exercises the existing chunker and retrieval pipeline independently of extraction quality. PDF parsing and scanned documents require separate evaluations.

The dataset deliberately places similar wording, models, identifiers, and numeric limits in different manuals. This makes it possible to observe retrieval of plausible but incorrect evidence. The exact same alert codes can have different meanings on the V300 and V500, for example.

## Files

- `vela-v300-manual.txt` — Original starter manual for a bench labeler.
- `vela-v500-manual.txt` — Second labeler with overlapping identifiers and different specifications.
- `nova-n40-manual.txt` — Inspection station with distinct identifiers and workflows.
- `orbit-o20-manual.txt` — Sorting console with its own terminology and procedures.
- `dataset.json` — The question labels and the filenames of the four documents.

## Question labels

There are 36 questions, with six questions in each category (semantic, exact identifier, numerical, multi-step, ambiguous, and unanswerable). The `category` identifies what the question tests. The separate `answerability` field records how the assistant should respond.

The dataset contains 23 answerable questions, 7 ambiguous questions, and 6 unanswerable questions. The original three starter questions are preserved. Because the expanded corpus includes a second labeler with a different E-17 definition, the original question about E-17 is now ambiguous. A new model-specific question retains the original V300 test.

Each question has an expected answer and, where applicable, verbatim evidence excerpts from its reference manuals. Ambiguous questions include evidence for competing interpretations and expect clarification or an explicit conditional answer. Unanswerable questions contain no evidence labels and expect abstention.

Each evidence excerpt is verified to occur in its reference document and to fit within at least one baseline chunk (1,000 characters, 150-character overlap). The original chunking rules produce 12 chunks across the four manuals. Retrieval evaluation uses evidence excerpts independently of chunk IDs, allowing the same labels to remain useful as chunking strategies change. When comparing another chunking strategy, inspect whether any previously accessible excerpts now span chunk boundaries, as this can change exact excerpt matching.

The 24 development questions support experiment design and tuning. The 12 holdout questions support a final comparison after changes are selected. Avoid adjusting an experiment specifically to the holdout questions.

These questions are small synthetic benchmark examples. They do not establish reliability for real industrial documentation, equipment, or safety-critical tasks.
