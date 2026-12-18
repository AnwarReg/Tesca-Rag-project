"""Offline regression checks for controlled evaluation comparisons."""

import copy
import unittest
from types import SimpleNamespace

from run_evaluation import prepare_replay, summarize


class ReplayTests(unittest.TestCase):
    def setUp(self):
        # Include a saved, known passage with Phase 1 metadata (no explicit strategy).
        self.documents = [{"filename": "manual.txt", "sha256": "fixture", "chunk_count": 1}]
        self.settings = {"dataset_sha256": "dataset", "split": "dev", "top_k": 5,
                         "embedding_model": "embedding", "documents": self.documents}
        self.question = {"id": "q1", "question": "What is the speed?"}
        self.saved = {**self.settings, "results": [{**self.question, "error": None,
                      "ranked_passages": [{"rank": 1, "filename": "manual.txt", "content": "Speed: 10."}]}]}
        self.report = {**self.settings, "chunk_strategy": "character"}
        self.fixtures = [(self.documents[0], [SimpleNamespace(content="Speed: 10.")])]

    def test_phase_one_replay(self):
        replay = prepare_replay(self.saved, self.report, [self.question], self.fixtures)
        self.assertEqual(replay["q1"]["ranked_passages"][0]["content"], "Speed: 10.")

    def test_changed_strategy_rejected(self):
        with self.assertRaisesRegex(ValueError, "chunk strategy"):
            prepare_replay(self.saved, {**self.report, "chunk_strategy": "words"},
                           [self.question], self.fixtures)

    def test_modified_passage_rejected(self):
        saved = copy.deepcopy(self.saved)
        saved["results"][0]["ranked_passages"][0]["content"] = "Speed: 20."
        with self.assertRaisesRegex(ValueError, "altered"):
            prepare_replay(saved, self.report, [self.question], self.fixtures)


class CitationSummaryTests(unittest.TestCase):
    def test_citation_grades_have_applicable_denominator(self):
        # Unscored cases (including pure abstentions and legacy answers) remain null.
        row = {"answer": "Speed: 10.", "answerability": "answerable", "error": None,
               "grade": {"correct": True, "faithful": True, "abstained": False},
               "usage": {"model_version": "model-version"}, "recall_at_k": 1.0,
               "reciprocal_rank": 1.0, "retrieval_seconds": None, "generation_seconds": 1.0,
               "query_seconds": None, "estimated_generation_usd": None}
        supported = {**row, "grade": {**row["grade"], "citation_supported": True},
                     "citations": [{"page_start": None}]}
        unsupported = {**row, "grade": {**row["grade"], "citation_supported": False}}
        report = summarize({"questions_selected": 3, "results": [row, supported, unsupported]})
        self.assertEqual(report["citation_accuracy"], {"value": 0.5, "n": 2})
        self.assertEqual(report["questions_with_citations"], 1)
        self.assertEqual(report["citations_with_page_metadata"], 0)
        self.assertEqual(report["reported_generation_model_versions"], ["model-version"])


if __name__ == "__main__":
    unittest.main()
