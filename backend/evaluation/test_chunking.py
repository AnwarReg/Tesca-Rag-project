"""Local, network-free chunking and provenance regression checks."""

import unittest

from app.services.chunking import (
    STRATEGIES,
    baseline_chunk,
    chunk_pages,
)


class ChunkingTests(unittest.TestCase):
    def test_character_strategy_matches_original_windows(self):
        # Keep the original final short overlapping window for comparability.
        text = "A" * 850 + "B" * 850 + "C" * 10
        expected = [text[start : start + 1000] for start in range(0, len(text), 850)]
        self.assertEqual(baseline_chunk(text), expected)
        self.assertEqual([chunk.content for chunk in chunk_pages([(None, text)], "character")], expected)

    def test_character_and_word_strategies_retain_page_ranges(self):
        # An empty page between text pages still keeps the true physical range.
        pages = [(1, "First page"), (2, ""), (3, "Third page")]
        for strategy in ("character", "words"):
            chunk = chunk_pages(pages, strategy)[0]
            self.assertEqual((chunk.page_start, chunk.page_end), (1, 3))
            self.assertEqual(chunk.content, "First page\n\nThird page")

    def test_sections_retain_headings_and_respect_page_boundaries(self):
        pages = [(1, "Manual\n\n1. Reset\nReset instructions.\n\n2. Inspect\nInspection instructions."),
                 (2, "3. Verify\nVerification instructions.")]
        chunks = chunk_pages(pages, "section")
        self.assertEqual(chunk_pages(pages), chunks)
        self.assertEqual([chunk.page_start for chunk in chunks], [1, 1, 2])
        self.assertEqual([chunk.page_end for chunk in chunks], [1, 1, 2])
        self.assertTrue(chunks[0].content.startswith("Manual\n\n1. Reset"))
        self.assertTrue(chunks[1].content.startswith("2. Inspect"))

    def test_unstructured_long_page_falls_back_to_character_windows(self):
        # Extracted PDFs with unrecognized headings still remain searchable.
        text = "Unstructured paragraph. " * 90
        chunks = chunk_pages([(7, text)], "section")
        self.assertEqual([chunk.content for chunk in chunks], baseline_chunk(text))
        self.assertTrue(all((chunk.page_start, chunk.page_end) == (7, 7) for chunk in chunks))

    def test_unknown_page_and_blank_input(self):
        for strategy in STRATEGIES:
            self.assertEqual(chunk_pages([(None, "   ")], strategy), [])
            chunks = chunk_pages([(None, "Extracted text without physical page data")], strategy)
            self.assertEqual((chunks[0].page_start, chunks[0].page_end), (None, None))

    def test_word_strategy_preserves_exact_text_and_overlap(self):
        words = [f"word-{i}" for i in range(180)]
        text = " ".join(words)
        chunks = chunk_pages([(None, text)], "words")
        self.assertEqual(chunks[0].content, " ".join(words[:170]))
        self.assertEqual(chunks[1].content, " ".join(words[145:]))
        self.assertEqual(chunks[0].content.split()[-25:], chunks[1].content.split()[:25])


if __name__ == "__main__":
    unittest.main()
