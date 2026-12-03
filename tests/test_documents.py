import unittest

from docx import Document

from resume_templates import TEMPLATES, render_resume
from app_utils.docx_export import build_resume_docx, build_text_docx
from app_utils.pdf_export import build_resume_pdf, build_text_pdf


class DocumentExportTests(unittest.TestCase):
    def setUp(self):
        self.resume = {
            "full_name": "Alex Example",
            "email": "alex@example.com",
            "professional_summary": "Python developer",
            "education": [
                {"degree": "BSc", "institution": "Example University", "graduation_year": "2025"}
            ],
            "projects": [{"title": "Portfolio", "description": "A project " * 100}],
        }

    def test_all_templates_escape_resume_data(self):
        malicious = {**self.resume, "full_name": "<script>alert(1)</script>"}
        for template in TEMPLATES:
            with self.subTest(template=template):
                html = render_resume(malicious, template)
                self.assertNotIn("<script>", html)
                self.assertIn("&lt;script&gt;", html)
                self.assertNotIn(
                    'href="javascript:',
                    render_resume({**self.resume, "linkedin": "javascript:alert(1)"}, template),
                )

    def test_pdf_exports_are_valid_pdf_bytes(self):
        for template in TEMPLATES:
            with self.subTest(template=template):
                self.assertTrue(build_resume_pdf(self.resume, template).startswith(b"%PDF"))
        self.assertTrue(build_text_pdf("Cover Letter", "Hello\n\nWorld").startswith(b"%PDF"))

    def test_word_exports_are_readable_documents(self):
        for template in TEMPLATES:
            with self.subTest(template=template):
                resume_doc = Document(__import__("io").BytesIO(build_resume_docx(self.resume, template)))
                self.assertIn("Alex Example", [p.text for p in resume_doc.paragraphs])
        letter_doc = Document(__import__("io").BytesIO(build_text_docx("Letter", "Hello")))
        self.assertIn("Hello", [p.text for p in letter_doc.paragraphs])


if __name__ == "__main__":
    unittest.main()
