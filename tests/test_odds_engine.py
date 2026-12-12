import unittest
from datetime import datetime, timezone, timedelta

from polymarket.odds_engine import analyze_independent_probability


class IndependentOddsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 13, 0, 0, tzinfo=timezone.utc)

    def evidence(self):
        stamp = self.now.isoformat()
        return [
            {"source": "source-a", "probability": 0.70, "confidence": 0.9, "observed_at": stamp},
            {"source": "source-b", "probability": 0.60, "confidence": 0.8, "observed_at": stamp},
        ]

    def test_combines_two_independent_fresh_sources(self):
        result = analyze_independent_probability(self.evidence(), 0.55, self.now)
        self.assertEqual(result["status"], "READY")
        self.assertGreater(result["independent_probability"], 0.55)
        self.assertEqual(result["sources_used"], 2)

    def test_one_source_is_not_enough(self):
        result = analyze_independent_probability(self.evidence()[:1], 0.55, self.now)
        self.assertIsNone(result["independent_probability"])
        self.assertEqual(result["status"], "INSUFFICIENT_INDEPENDENT_EVIDENCE")

    def test_duplicate_source_does_not_count_twice(self):
        rows = self.evidence()
        rows[1]["source"] = rows[0]["source"]
        result = analyze_independent_probability(rows, 0.55, self.now)
        self.assertEqual(result["sources_used"], 1)
        self.assertIsNone(result["edge"])

    def test_stale_source_is_rejected(self):
        rows = self.evidence()
        rows[0]["observed_at"] = (self.now - timedelta(hours=1)).isoformat()
        result = analyze_independent_probability(rows, 0.55, self.now)
        self.assertEqual(result["sources_used"], 1)
        self.assertIsNone(result["independent_probability"])


if __name__ == "__main__":
    unittest.main()
