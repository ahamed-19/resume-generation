import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class AuthUiTests(unittest.TestCase):
    def test_logged_out_signup_starts_blank_and_registers_only_public_page(self):
        config = {
            "SUPABASE_URL": "https://project.invalid",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
        }

        def fake_setting(name, default=""):
            return config.get(name, default)

        with (
            patch("modules.database.setting", side_effect=fake_setting),
            patch("modules.database.create_client", return_value=object()),
        ):
            app = AppTest.from_file(str(APP_PATH), default_timeout=15).run()
            self.assertFalse(app.exception)
            self.assertEqual(
                [page["page_name"] for page in app._registered_pages.values()],
                ["Sign in"],
            )

            app.segmented_control(key="auth_mode").set_value("Create account").run()

        self.assertFalse(app.exception)
        name_input = next(widget for widget in app.text_input if widget.label == "Full name")
        self.assertEqual(name_input.value, "")
        self.assertEqual(
            [page["page_name"] for page in app._registered_pages.values()],
            ["Sign in"],
        )


if __name__ == "__main__":
    unittest.main()
