import unittest

from app_utils.validation import (
    sanitize_text,
    validate_cover_letter,
    validate_email,
    validate_resume,
    validate_url,
)


class ValidationTests(unittest.TestCase):
    def test_valid_email_and_urls(self):
        self.assertTrue(validate_email("alex@example.com"))
        self.assertTrue(validate_url("https://example.com/profile"))
        self.assertTrue(validate_url(""))

    def test_invalid_email_and_unsafe_url(self):
        self.assertFalse(validate_email("not-an-email"))
        self.assertFalse(validate_url("javascript:alert(1)"))
        self.assertFalse(validate_url("https:// bad.example"))

    def test_resume_required_fields_and_links(self):
        self.assertEqual(validate_resume({}), [
            "Full name is required.",
            "Email address is required.",
        ])
        errors = validate_resume({
            "full_name": "Alex Example",
            "email": "alex@example.com",
            "linkedin": "javascript:alert(1)",
        })
        self.assertEqual(len(errors), 1)
        self.assertIn("LinkedIn", errors[0])

    def test_cover_letter_required_fields(self):
        errors = validate_cover_letter({
            "applicant_name": "Alex",
            "email": "bad",
            "company_name": "",
            "job_position": "",
        })
        self.assertEqual(len(errors), 3)

    def test_sanitize_text_removes_controls_and_limits_length(self):
        self.assertEqual(sanitize_text("  hello\x00world  "), "helloworld")
        self.assertEqual(sanitize_text("abcdef", max_length=3), "abc")


if __name__ == "__main__":
    unittest.main()
