import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api" / "src"))

from enterprise_ai_ops.quality.evaluator import (  # noqa: E402
    EXPECTED_CORPUS_HASH,
    evaluate,
    load_corpus,
)

CORPUS = ROOT / "quality" / "m4-a2a-corpus-v1.json"


class QualityCorpusTests(unittest.TestCase):
    def test_m4_a2a_corpus_passes_and_binds_hash(self) -> None:
        corpus, digest = load_corpus(CORPUS)
        result = evaluate(CORPUS)

        self.assertTrue(corpus.simulation_only)
        self.assertEqual(len(corpus.cases), 7)
        self.assertEqual(result.failed, 0)
        self.assertEqual(result.passed, result.cases_run)
        self.assertEqual(result.corpus_hash, digest)
        self.assertEqual(digest, EXPECTED_CORPUS_HASH)

    def test_tampered_corpus_hash_is_rejected(self) -> None:
        with self.subTest():
            copied = CORPUS.read_text() + "\n"
            temp = CORPUS.with_name("tampered-test.json")
            temp.write_text(copied)
            try:
                with self.assertRaisesRegex(ValueError, "pinned baseline"):
                    evaluate(temp)
            finally:
                temp.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
