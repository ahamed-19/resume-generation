import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from modules.ai_generator import (
    GeminiConfigurationError,
    GeminiGenerationError,
    generate_json,
)
from modules.skill_analyzer import analyze_job_description


class GeminiParsingTests(unittest.TestCase):
    @patch("modules.ai_generator._client")
    def test_generate_json_parses_object_response(self, client_factory):
        client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=Mock(
                    return_value=SimpleNamespace(text='{"summary": "Grounded"}')
                )
            )
        )
        client_factory.return_value = (client, "gemini-test")
        self.assertEqual(generate_json("prompt"), {"summary": "Grounded"})

    @patch("modules.ai_generator.load_dotenv")
    def test_missing_api_key_is_a_clear_configuration_error(self, _load_dotenv):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(GeminiConfigurationError, "GEMINI_API_KEY"):
                generate_json("prompt")

    @patch("modules.ai_generator._client")
    def test_invalid_json_is_rejected(self, client_factory):
        client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=Mock(
                    return_value=SimpleNamespace(text="not-json")
                )
            )
        )
        client_factory.return_value = (client, "gemini-test")
        with self.assertRaisesRegex(GeminiGenerationError, "valid JSON"):
            generate_json("prompt")


class SkillAnalysisTests(unittest.TestCase):
    @patch("modules.skill_analyzer.generate_json")
    def test_matches_are_validated_and_recommendations_stay_separate(self, generate):
        generate.return_value = {
            "required_skills": ["JavaScript", "SQL"],
            "skill_matches": [
                {"required_skill": "JavaScript", "user_skill": "JS"},
                {"required_skill": "SQL", "user_skill": "Made up skill"},
            ],
            "transferable_skills": ["Debugging"],
            "recommended_skills": ["SQL"],
            "project_ideas": ["Build a query dashboard"],
            "analysis": "JavaScript experience is relevant.",
        }
        result = analyze_job_description(
            "Requires JavaScript and SQL.",
            ["JS", "Debugging"],
            {"experiences": [{"responsibilities": "Built browser applications."}]},
        )
        self.assertEqual(result["matching_skills"], ["JavaScript"])
        self.assertEqual(result["missing_skills"], ["SQL"])
        self.assertEqual(result["compatibility_score"], 50)
        self.assertEqual(result["recommended_skills"], ["SQL"])
        self.assertEqual(result["skill_matches"][0]["user_skill"], "JS")


if __name__ == "__main__":
    unittest.main()
