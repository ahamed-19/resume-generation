import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch, sentinel

from streamlit.errors import StreamlitSecretNotFoundError

import modules.ai_generator as ai_generator
from modules.ai_generator import (
    GeminiConfigurationError,
    GeminiGenerationError,
    _client,
    generate_json,
    get_configuration_status,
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
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(ai_generator, "st", SimpleNamespace(secrets={})),
        ):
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


class GeminiConfigurationTests(unittest.TestCase):
    @patch("modules.ai_generator.load_dotenv")
    def test_configuration_status_reports_presence_without_values(self, _load_dotenv):
        secrets = {"GEMINI_API_KEY": "unit-test-cloud-key"}
        with (
            patch.dict(
                os.environ,
                {"GEMINI_API_KEY": "unit-test-environment-key"},
                clear=True,
            ),
            patch.object(ai_generator, "st", SimpleNamespace(secrets=secrets)),
        ):
            status = get_configuration_status()

        self.assertEqual(
            status,
            {
                "streamlit_secret_exists": True,
                "environment_variable_exists": True,
                "resolved_api_key_available": True,
            },
        )
        self.assertNotIn("unit-test-cloud-key", repr(status))
        self.assertNotIn("unit-test-environment-key", repr(status))

    @patch("modules.ai_generator.load_dotenv")
    def test_configuration_status_when_secret_is_unavailable(self, _load_dotenv):
        class MissingSecrets:
            @property
            def secrets(self):
                raise StreamlitSecretNotFoundError("No secrets configured")

        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(ai_generator, "st", MissingSecrets()),
        ):
            status = get_configuration_status()

        self.assertEqual(
            status,
            {
                "streamlit_secret_exists": False,
                "environment_variable_exists": False,
                "resolved_api_key_available": False,
            },
        )

    @patch("modules.ai_generator.genai.Client")
    @patch("modules.ai_generator.load_dotenv")
    def test_local_dotenv_values_configure_client(self, load_dotenv, client_factory):
        def load_local_environment():
            os.environ["GEMINI_API_KEY"] = "unit-test-local-key"
            os.environ["GEMINI_MODEL"] = "local-model"

        load_dotenv.side_effect = load_local_environment
        client_factory.return_value = sentinel.client
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(ai_generator, "st", SimpleNamespace(secrets={})),
        ):
            client, model = _client()

        self.assertIs(client, sentinel.client)
        self.assertEqual(model, "local-model")
        load_dotenv.assert_called_once_with()
        client_factory.assert_called_once()
        self.assertEqual(
            client_factory.call_args.kwargs["api_key"],
            "unit-test-local-key",
        )

    @patch("modules.ai_generator.genai.Client")
    @patch("modules.ai_generator.load_dotenv")
    def test_streamlit_secrets_configure_client(self, _load_dotenv, client_factory):
        client_factory.return_value = sentinel.client
        secrets = {
            "GEMINI_API_KEY": "unit-test-cloud-key",
            "GEMINI_MODEL": "cloud-model",
        }
        with (
            patch.dict(
                os.environ,
                {
                    "GEMINI_API_KEY": "environment-key",
                    "GEMINI_MODEL": "environment-model",
                },
                clear=True,
            ),
            patch.object(ai_generator, "st", SimpleNamespace(secrets=secrets)),
        ):
            client, model = _client()

        self.assertIs(client, sentinel.client)
        self.assertEqual(model, "cloud-model")
        self.assertEqual(
            client_factory.call_args.kwargs["api_key"],
            "unit-test-cloud-key",
        )

    @patch("modules.ai_generator.genai.Client")
    @patch("modules.ai_generator.load_dotenv")
    def test_model_defaults_when_not_configured(self, _load_dotenv, client_factory):
        client_factory.return_value = sentinel.client
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "unit-test-key"}, clear=True),
            patch.object(ai_generator, "st", SimpleNamespace(secrets={})),
        ):
            _, model = _client()

        self.assertEqual(model, "gemini-2.5-flash")

    @patch("modules.ai_generator.load_dotenv")
    def test_missing_secrets_and_environment_raise_clear_error(self, _load_dotenv):
        class MissingSecrets:
            @property
            def secrets(self):
                raise StreamlitSecretNotFoundError("No secrets configured")

        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(ai_generator, "st", MissingSecrets()),
        ):
            with self.assertRaisesRegex(
                GeminiConfigurationError,
                "local .env file or environment.*Streamlit Community Cloud secrets",
            ):
                _client()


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
