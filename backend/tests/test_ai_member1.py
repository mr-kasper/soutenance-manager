import os
import unittest
from unittest.mock import patch

from app.services import ai


class Member1AITests(unittest.TestCase):
    def test_pdf_text_extraction_from_text_file_is_safe(self):
        self.assertEqual(ai.extract_pdf_text("/missing/report.pdf"), "[Unable to extract text from PDF]")

    def test_openrouter_token_absence_returns_no_remote_result(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(ai._openrouter_request("openrouter/free", {"inputs": "test"}))

    def test_classification_fallback_is_normalized(self):
        with patch.object(ai, "_openrouter_classification", return_value=None):
            result = ai.classify_domain("IoT sensors and smart home security", "IoT")
        self.assertEqual(set(result), {"IoT", "Other"})
        self.assertEqual(sum(result.values()), 1.0)

    def test_extractive_summary_is_content_based(self):
        content = (
            "We propose a secure IoT framework for smart homes. "
            "The method uses encryption and intrusion detection. "
            "The results show improved attack prevention."
        )
        result = ai._extractive_summary(content, "IoT Thesis")
        self.assertIn("IoT", result)
        self.assertGreater(len(result), 30)

    def test_similarity_fallback_is_between_zero_and_one(self):
        result = ai.similarity_score(
            "a smart home IoT security framework using sensors and encryption",
            [{"id": 1, "title": "Previous", "content": "smart home sensors use encryption security"}],
        )
        self.assertIsNotNone(result)
        self.assertGreaterEqual(result["max_similarity"], 0.0)
        self.assertLessEqual(result["max_similarity"], 1.0)

    def test_local_embedding_similarity_distinguishes_topics(self):
        similar = ai._cosine_similarity(
            "IoT smart home sensors use encryption",
            "Smart home IoT devices use secure communication",
        )
        unrelated = ai._cosine_similarity(
            "IoT smart home sensors use encryption",
            "A mobile application displays student grades",
        )
        self.assertIsNotNone(similar)
        self.assertIsNotNone(unrelated)
        self.assertGreater(similar, unrelated)

    def test_openrouter_error_returns_no_result_and_updates_status(self):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-token"}, clear=False):
            with patch("app.services.ai.OpenAI") as mocked_client:
                mocked_client.return_value.chat.completions.create.side_effect = Exception(
                    "401 Unauthorized"
                )
                result = ai._openrouter_request(
                    "openrouter/free",
                    {"inputs": "Summarize this thesis"},
                )
        self.assertIsNone(result)
        self.assertIn("401", ai.AI_RUNTIME_STATUS["last_error"])

    def test_malformed_openrouter_json_returns_fallback(self):
        with patch.object(ai, "_extract_generated_text", return_value="not-json"):
            with patch.object(ai, "_openrouter_request", return_value=[{"generated_text": "not-json"}]):
                result = ai._openrouter_classification(
                    "IoT security report",
                    ["Web", "AI", "IoT", "Other"],
                )
        self.assertIsNone(result)

    def test_openrouter_error_end_to_end_uses_summary_fallback(self):
        with patch.object(ai, "_openrouter_request", return_value=None):
            result = ai.summarize(
                "IoT thesis",
                pdf_path="/missing/report.pdf",
            )
        self.assertIn("IoT thesis", result)
        self.assertNotIn("Summary unavailable", result)

    def test_jury_reasoning_fallback_extracts_live_specialties(self):
        from app.services.jury_ai import suggest_jury_members

        with patch(
            "app.services.jury_ai._openrouter_request",
            return_value={
                "choices": [{
                    "message": {
                        "content": None,
                        "reasoning": "The IoT thesis uses distributed systems and machine learning.",
                        "reasoning_details": [],
                    }
                }]
            },
        ):
            result = suggest_jury_members(
                "IoT Security",
                {"IoT": 0.85},
                [
                    {"id": 3, "name": "Prof El", "specialty": "Machine Learning"},
                    {"id": 4, "name": "Bob Prof2", "specialty": "Distributed Systems"},
                ],
            )
        self.assertEqual(len(result), 2)
        self.assertTrue(all("OpenRouter" in item["reason"] for item in result))


if __name__ == "__main__":
    unittest.main()
