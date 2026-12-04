import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import modules.database as database
from modules.auth import (
    login,
    logout,
    register,
    resend_confirmation,
    verify_email_confirmation,
)
from modules.document_manager import (
    dashboard_statistics,
    delete_document,
    download_document,
    list_documents,
    save_document,
)
from modules.profile_manager import (
    ensure_user_profile,
    get_profile,
    list_profiles,
    profile_to_resume,
    save_profile,
)
from modules.database import (
    SupabaseOperationError,
    authenticated_client,
    require_success,
)


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.head = False
        self.count_requested = False
        self.single_result = False

    def select(self, *_args, **kwargs):
        self.head = kwargs.get("head", False)
        self.count_requested = kwargs.get("count") == "exact"
        return self

    def eq(self, field, value):
        self.filters.append((field, value))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def ilike(self, *_args):
        return self

    def limit(self, *_args):
        return self

    def maybe_single(self):
        self.single_result = True
        return self

    def single(self):
        self.single_result = True
        return self

    def execute(self):
        rows = [
            row
            for row in self.rows
            if all(row.get(field) == value for field, value in self.filters)
        ]
        return SimpleNamespace(
            data=(
                None
                if self.head
                else (rows[0] if self.single_result and rows else None)
                if self.single_result
                else rows
            ),
            count=len(rows) if self.count_requested else None,
        )


class FakeDatabaseClient:
    def __init__(self, tables):
        self.tables = tables
        self.queries = []

    def table(self, name):
        query = FakeQuery(self.tables[name])
        self.queries.append((name, query))
        return query


class SupabaseConfigurationTests(unittest.TestCase):
    @patch("modules.database.load_dotenv")
    def test_streamlit_secret_takes_precedence_over_environment(self, _load_dotenv):
        with (
            patch.dict(os.environ, {"SUPABASE_URL": "https://env.example"}, clear=True),
            patch.object(
                database,
                "st",
                SimpleNamespace(secrets={"SUPABASE_URL": "https://secret.example"}),
            ),
        ):
            self.assertEqual(database.setting("SUPABASE_URL"), "https://secret.example")

    @patch("modules.database.load_dotenv")
    def test_local_environment_is_used_when_no_secret_exists(self, _load_dotenv):
        with (
            patch.dict(os.environ, {"SUPABASE_URL": "https://env.example"}, clear=True),
            patch.object(database, "st", SimpleNamespace(secrets={})),
        ):
            self.assertEqual(database.setting("SUPABASE_URL"), "https://env.example")

    @patch("modules.database.create_client")
    @patch("modules.database.load_dotenv")
    def test_client_receives_supabase_url_and_anon_key(self, _load_dotenv, client_factory):
        client_factory.return_value = object()
        with (
            patch.dict(
                os.environ,
                {
                    "SUPABASE_URL": "https://project.example",
                    "SUPABASE_ANON_KEY": "public-anon-key",
                },
                clear=True,
            ),
            patch.object(database, "st", SimpleNamespace(secrets={})),
        ):
            database.create_supabase_client()

        client_factory.assert_called_once_with(
            "https://project.example",
            "public-anon-key",
        )

    @patch("modules.database.create_client")
    @patch("modules.database.load_dotenv")
    def test_client_accepts_publishable_key_name(
        self, _load_dotenv, client_factory
    ):
        client_factory.return_value = object()
        with (
            patch.dict(
                os.environ,
                {
                    "SUPABASE_URL": "https://project.example",
                    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_public-key",
                },
                clear=True,
            ),
            patch.object(database, "st", SimpleNamespace(secrets={})),
        ):
            database.create_supabase_client()

        client_factory.assert_called_once_with(
            "https://project.example",
            "sb_publishable_public-key",
        )

    @patch("modules.database.create_supabase_client")
    def test_authenticated_client_restores_tokens_on_a_fresh_client(self, client_factory):
        auth_session = SimpleNamespace(
            access_token="renewed-access",
            refresh_token="renewed-refresh",
            expires_at=456,
        )
        user = SimpleNamespace(
            id="user-1",
            email="person@example.com",
            email_confirmed_at="2026-01-01T00:00:00Z",
            user_metadata={"full_name": "A Person"},
        )
        auth = SimpleNamespace(
            set_session=Mock(return_value=SimpleNamespace(session=auth_session)),
            get_user=Mock(return_value=SimpleNamespace(user=user)),
        )
        client = SimpleNamespace(auth=auth)
        client_factory.return_value = client

        restored_client, restored_session = authenticated_client(
            {"access_token": "old-access", "refresh_token": "old-refresh"}
        )

        self.assertIs(restored_client, client)
        auth.set_session.assert_called_once_with("old-access", "old-refresh")
        self.assertEqual(restored_session["user_id"], "user-1")
        self.assertEqual(restored_session["profile_id"], "user-1")
        self.assertEqual(restored_session["access_token"], "renewed-access")

    @patch("modules.database.create_supabase_client")
    def test_authenticated_client_rejects_unverified_email(self, client_factory):
        user = SimpleNamespace(
            id="user-1",
            email="person@example.com",
            email_confirmed_at=None,
        )
        auth = SimpleNamespace(
            set_session=Mock(return_value=SimpleNamespace(session=None)),
            get_user=Mock(return_value=SimpleNamespace(user=user)),
        )
        client_factory.return_value = SimpleNamespace(auth=auth)

        with self.assertRaisesRegex(SupabaseOperationError, "email is not verified"):
            authenticated_client(
                {"access_token": "access", "refresh_token": "refresh"}
            )

    def test_database_failure_logs_provider_code_but_not_submitted_values(self):
        error = RuntimeError("request failed for person@example.com")
        error.code = "PGRST202"
        error.status = 404
        with patch("modules.database.logger.error") as log_error:
            with self.assertRaises(SupabaseOperationError):
                require_success("load dashboard statistics", lambda: (_ for _ in ()).throw(error))

        log_message = str(log_error.call_args)
        self.assertIn("PGRST202", log_message)
        self.assertIn("404", log_message)
        self.assertNotIn("person@example.com", log_message)


class SupabaseAuthTests(unittest.TestCase):
    def test_registration_sends_full_name_and_confirmation_redirect(self):
        auth = SimpleNamespace(
            sign_up=Mock(
                return_value=SimpleNamespace(
                    session=None,
                    user=SimpleNamespace(email_confirmed_at=None),
                )
            )
        )
        client = SimpleNamespace(auth=auth)

        self.assertIsNone(
            register(
                client,
                "A Person",
                " Person@example.com ",
                "correct-password",
                "https://studio.example/",
            )
        )
        auth.sign_up.assert_called_once_with(
            {
                "email": "person@example.com",
                "password": "correct-password",
                "options": {
                    "data": {"full_name": "A Person"},
                    "email_redirect_to": "https://studio.example/",
                },
            }
        )

    def test_login_returns_only_session_tokens_and_identity(self):
        session = SimpleNamespace(
            access_token="access",
            refresh_token="refresh",
            expires_at=123,
        )
        user = SimpleNamespace(
            id="user-1",
            email="person@example.com",
            email_confirmed_at="2026-01-01T00:00:00Z",
            user_metadata={"full_name": "A Person"},
        )
        auth = SimpleNamespace(
            sign_in_with_password=Mock(
                return_value=SimpleNamespace(session=session, user=user)
            )
        )

        result = login(SimpleNamespace(auth=auth), "person@example.com", "password")

        self.assertEqual(
            result,
            {
                "access_token": "access",
                "refresh_token": "refresh",
                "expires_at": 123,
                "user_id": "user-1",
                "profile_id": "user-1",
                "email": "person@example.com",
                "full_name": "A Person",
            },
        )

    def test_login_denies_unverified_email(self):
        session = SimpleNamespace(
            access_token="access",
            refresh_token="refresh",
            expires_at=123,
        )
        user = SimpleNamespace(
            id="user-1",
            email="person@example.com",
            email_confirmed_at=None,
        )
        auth = SimpleNamespace(
            sign_in_with_password=Mock(
                return_value=SimpleNamespace(session=session, user=user)
            )
        )

        with self.assertRaisesRegex(SupabaseOperationError, "verify your email"):
            login(SimpleNamespace(auth=auth), "person@example.com", "password")

    def test_invalid_password_error_is_safe_and_specific(self):
        auth = SimpleNamespace(
            sign_in_with_password=Mock(
                side_effect=RuntimeError("Invalid login credentials")
            )
        )
        with self.assertRaisesRegex(SupabaseOperationError, "email or password is incorrect"):
            login(SimpleNamespace(auth=auth), "person@example.com", "password")

    def test_login_rejects_invalid_email_before_auth_request(self):
        auth = SimpleNamespace(sign_in_with_password=Mock())
        with self.assertRaisesRegex(ValueError, "valid email"):
            login(SimpleNamespace(auth=auth), "not-an-email", "correct-password")
        auth.sign_in_with_password.assert_not_called()

    def test_login_rejects_empty_or_oversized_password_before_auth_request(self):
        auth = SimpleNamespace(sign_in_with_password=Mock())
        for password in ("", "x" * 1025):
            with self.subTest(password_length=len(password)):
                with self.assertRaisesRegex(ValueError, "valid password"):
                    login(SimpleNamespace(auth=auth), "person@example.com", password)
        auth.sign_in_with_password.assert_not_called()

    def test_duplicate_registration_error_is_safe_and_specific(self):
        auth = SimpleNamespace(sign_up=Mock(side_effect=RuntimeError("User already registered")))
        with self.assertRaisesRegex(SupabaseOperationError, "already exists"):
            register(
                SimpleNamespace(auth=auth),
                "A Person",
                "person@example.com",
                "correct-password",
                "https://studio.example/",
            )

    def test_registration_validates_full_name_before_auth_request(self):
        auth = SimpleNamespace(sign_up=Mock())
        with self.assertRaisesRegex(ValueError, "full name"):
            register(
                SimpleNamespace(auth=auth),
                " ",
                "person@example.com",
                "correct-password",
                "https://studio.example/",
            )
        auth.sign_up.assert_not_called()

    def test_registration_rejects_supabase_session_when_confirmation_is_disabled(self):
        auth = SimpleNamespace(
            sign_up=Mock(
                return_value=SimpleNamespace(
                    session=SimpleNamespace(access_token="unverified-config"),
                    user=SimpleNamespace(email_confirmed_at=None),
                )
            )
        )
        with self.assertRaisesRegex(SupabaseOperationError, "confirmation is disabled"):
            register(
                SimpleNamespace(auth=auth),
                "A Person",
                "person@example.com",
                "correct-password",
                "https://studio.example/",
            )

    def test_resend_confirmation_uses_supabase_signup_resend(self):
        auth = SimpleNamespace(resend=Mock())
        resend_confirmation(
            SimpleNamespace(auth=auth),
            " Person@example.com ",
            "https://studio.example/",
        )
        auth.resend.assert_called_once_with(
            {
                "type": "signup",
                "email": "person@example.com",
                "options": {"email_redirect_to": "https://studio.example/"},
            }
        )

    def test_confirmation_token_is_verified_as_signup(self):
        user = SimpleNamespace(email_confirmed_at="2026-01-01T00:00:00Z")
        auth = SimpleNamespace(
            verify_otp=Mock(return_value=SimpleNamespace(user=user))
        )
        verify_email_confirmation(SimpleNamespace(auth=auth), "confirmation-hash")
        auth.verify_otp.assert_called_once_with(
            {"token_hash": "confirmation-hash", "type": "signup"}
        )

    def test_expired_confirmation_link_is_reported_without_provider_details(self):
        auth = SimpleNamespace(
            verify_otp=Mock(side_effect=RuntimeError("Token has expired"))
        )
        with self.assertRaisesRegex(
            SupabaseOperationError,
            "Could not verify your email confirmation link",
        ):
            verify_email_confirmation(
                SimpleNamespace(auth=auth),
                "expired-confirmation-hash",
            )

    def test_logout_clears_supabase_auth_session(self):
        auth = SimpleNamespace(sign_out=Mock())
        logout(SimpleNamespace(auth=auth))
        auth.sign_out.assert_called_once_with()


class SupabaseDataTests(unittest.TestCase):
    class ProfileTable:
        def __init__(self, rows=None):
            self.rows = list(rows or [])
            self.filters = []
            self.pending = None
            self.single_result = False
            self.upserts = []

        def select(self, *_args):
            return self

        def limit(self, _limit):
            return self

        def eq(self, field, value):
            self.filters.append((field, value))
            return self

        def maybe_single(self):
            self.single_result = True
            return self

        def single(self):
            self.single_result = True
            return self

        def upsert(self, row, **kwargs):
            self.upserts.append((dict(row), kwargs))
            self.pending = (dict(row), kwargs)
            return self

        def execute(self):
            if self.pending:
                row, kwargs = self.pending
                existing_index = next(
                    (i for i, existing in enumerate(self.rows) if existing.get("id") == row["id"]),
                    None,
                )
                if existing_index is None:
                    self.rows.append(row)
                elif not kwargs.get("ignore_duplicates"):
                    self.rows[existing_index] = row
                self.pending = None
                return SimpleNamespace(data=[row])
            rows = [
                row
                for row in self.rows
                if all(row.get(field) == value for field, value in self.filters)
            ]
            self.filters = []
            return SimpleNamespace(data=rows)

    def test_first_login_creates_profile_using_auth_uuid_as_primary_key(self):
        table = self.ProfileTable()
        profile = ensure_user_profile(
            SimpleNamespace(table=Mock(return_value=table)),
            "auth-user-uuid",
            full_name="A Person",
            email="person@example.com",
        )

        self.assertEqual(profile["id"], "auth-user-uuid")
        self.assertEqual(profile["full_name"], "A Person")
        self.assertEqual(profile["email"], "person@example.com")
        self.assertEqual(profile["education"], [])
        self.assertEqual(len(table.rows), 1)
        row, options = table.upserts[0]
        self.assertEqual(options, {"on_conflict": "id", "ignore_duplicates": True})
        self.assertNotIn("user_id", row)
        self.assertIn("profile_metadata", row)

    def test_first_login_handles_none_response_for_missing_profile(self):
        class NoRowResponseTable(SupabaseDataTests.ProfileTable):
            def __init__(self):
                super().__init__()
                self.first_select = True

            def execute(self):
                if self.first_select and not self.pending:
                    self.first_select = False
                    self.filters = []
                    return None
                return super().execute()

        table = NoRowResponseTable()
        profile = ensure_user_profile(
            SimpleNamespace(table=Mock(return_value=table)),
            "auth-user-uuid",
            full_name="A Person",
        )
        self.assertEqual(profile["id"], "auth-user-uuid")
        self.assertEqual(len(table.rows), 1)

    def test_existing_profile_is_loaded_without_duplicate_or_overwrite(self):
        table = self.ProfileTable(
            [{
                "id": "auth-user-uuid",
                "full_name": "Saved Name",
                "phone": "555-0100",
                "headline": "Engineer",
                "education": [{"degree": "BSc"}],
                "skills": [{"category": "framework", "name": "Streamlit"}],
                "experience": [{"company": "Example"}],
                "projects": [{"title": "Studio"}],
                "profile_metadata": {"location": "Saved location", "email": "saved@example.com"},
            }]
        )
        profile = ensure_user_profile(
            SimpleNamespace(table=Mock(return_value=table)),
            "auth-user-uuid",
            full_name="Changed Auth Name",
            email="changed@example.com",
        )

        self.assertEqual(profile["full_name"], "Saved Name")
        self.assertEqual(profile["location"], "Saved location")
        self.assertEqual(profile["experiences"], [{"company": "Example"}])
        self.assertEqual(profile["frameworks"], ["Streamlit"])
        self.assertEqual(table.upserts, [])

    def test_profile_queries_use_id_and_reject_another_profile_id(self):
        table = self.ProfileTable([
            {"id": "user-1", "full_name": "A Person"},
            {"id": "user-2", "full_name": "Other Person"},
        ])
        client = SimpleNamespace(table=Mock(return_value=table))

        profiles = list_profiles(client, "user-1")
        self.assertEqual([profile["id"] for profile in profiles], ["user-1"])
        self.assertEqual(table.filters, [])
        self.assertIsNone(get_profile(client, "user-1", "user-2"))

    def test_profile_save_matches_schema_and_preserves_jsonb_sections(self):
        table = self.ProfileTable(
            [{"id": "authenticated-user", "full_name": "ahamed"}]
        )
        profile_id = save_profile(
            SimpleNamespace(table=Mock(return_value=table)),
            "authenticated-user",
            {
                "id": "untrusted-profile-id",
                "user_id": "attacker-controlled",
                "full_name": "A Person",
                "email": "person@example.com",
                "phone": "555-0100",
                "target_role": "Engineer",
                "professional_summary": "Experienced engineer.",
                "location": "Remote",
                "education": [{"degree": "BSc"}],
                "skills": [{"category": "framework", "name": "Streamlit"}],
                "experiences": [{"company": "Example"}],
                "projects": [{"title": "Studio"}],
                "certifications": [{"name": "Python"}],
                "profile_metadata": {"custom_field": "keep"},
            },
        )
        payload, options = table.upserts[0]

        self.assertEqual(profile_id, "authenticated-user")
        self.assertEqual(options, {"on_conflict": "id"})
        self.assertEqual(payload["id"], "authenticated-user")
        self.assertNotIn("user_id", payload)
        self.assertEqual(payload["headline"], "Engineer")
        self.assertEqual(payload["education"], [{"degree": "BSc"}])
        self.assertEqual(payload["skills"], [{"category": "framework", "name": "Streamlit"}])
        self.assertEqual(payload["experience"], [{"company": "Example"}])
        self.assertEqual(payload["projects"], [{"title": "Studio"}])
        self.assertEqual(payload["profile_metadata"]["professional_summary"], "Experienced engineer.")
        self.assertEqual(payload["profile_metadata"]["certifications"], [{"name": "Python"}])
        self.assertEqual(payload["profile_metadata"]["custom_field"], "keep")
        self.assertEqual(table.rows[0]["full_name"], "A Person")

    def test_profile_save_errors_if_supabase_does_not_update_the_name(self):
        class NoUpdateTable(SupabaseDataTests.ProfileTable):
            def execute(self):
                if self.pending:
                    self.pending = None
                    return SimpleNamespace(data=[])
                return super().execute()

        table = NoUpdateTable([{"id": "user-1", "full_name": "ahamed"}])
        client = SimpleNamespace(table=Mock(return_value=table))

        with self.assertRaisesRegex(SupabaseOperationError, "did not save the profile name"):
            save_profile(
                client,
                "user-1",
                {"full_name": "Different Name"},
            )

    def test_resume_profile_removes_database_identity_fields(self):
        profile = profile_to_resume(
            {
                "id": "profile-id",
                "user_id": "private-user-id",
                "updated_at": "timestamp",
                "full_name": "A Person",
                "experience": [
                    {"company": "Example"},
                ],
                "profile_metadata": {"location": "Remote"},
            }
        )

        self.assertNotIn("id", profile)
        self.assertNotIn("user_id", profile)
        self.assertNotIn("profile_metadata", profile)
        self.assertEqual(profile["experiences"], [{"company": "Example"}])
        self.assertEqual(profile["location"], "Remote")

    def test_dashboard_uses_profile_id_and_document_user_id(self):
        client = FakeDatabaseClient(
            {
                "profiles": [
                    {"id": "user-1"},
                    {"id": "user-2"},
                ],
                "resumes": [
                    {"id": "r1", "user_id": "user-1"},
                    {"id": "r2", "user_id": "user-2"},
                ],
                "cover_letters": [
                    {"id": "c1", "user_id": "user-1"},
                    {"id": "c2", "user_id": "user-2"},
                ],
            }
        )
        self.assertEqual(
            dashboard_statistics(client, "user-1"),
            {"profiles": 1, "resumes": 1, "cover_letters": 1, "documents": 2},
        )
        self.assertIn(("id", "user-1"), client.queries[0][1].filters)
        self.assertTrue(
            all(("user_id", "user-1") in query.filters for _, query in client.queries[1:])
        )

    def test_dashboard_returns_zero_for_empty_tables(self):
        client = FakeDatabaseClient(
            {"profiles": [], "resumes": [], "cover_letters": []}
        )
        self.assertEqual(
            dashboard_statistics(client, "new-user"),
            {"profiles": 0, "resumes": 0, "cover_letters": 0, "documents": 0},
        )

    def test_saved_documents_match_content_and_template_columns(self):
        saved = []

        class InsertQuery:
            def __init__(self, record):
                self.record = record

            def execute(self):
                saved.append(self.record)
                return SimpleNamespace(data=[{"id": "row-id", **self.record}])

        client = SimpleNamespace(
            table=Mock(
                side_effect=lambda _name: SimpleNamespace(
                    insert=InsertQuery
                )
            )
        )
        resume = {"full_name": "A Person", "education": [], "experiences": [], "projects": []}
        save_document(
            client,
            "user-1",
            document_type="resume",
            title="A Person resume",
            content=resume,
            template="Modern",
        )
        save_document(
            client,
            "user-1",
            document_type="cover_letter",
            title="Cover letter",
            content="Dear Hiring Team, ...",
        )

        self.assertEqual(saved[0]["content"], resume)
        self.assertEqual(saved[0]["template"], "Modern")
        self.assertEqual(saved[1]["content"], "Dear Hiring Team, ...")
        for row in saved:
            self.assertNotIn("storage_path", row)
            self.assertNotIn("file_name", row)
            self.assertNotIn("mime_type", row)
            self.assertNotIn("profile_id", row)
            self.assertNotIn("generation_id", row)

    def test_recent_documents_merge_tables_and_apply_user_filters(self):
        client = FakeDatabaseClient(
            {
                "resumes": [
                    {"id": "r1", "user_id": "user-1", "created_at": "2026-01-03"},
                    {"id": "r2", "user_id": "user-2", "created_at": "2026-01-04"},
                ],
                "cover_letters": [
                    {"id": "c1", "user_id": "user-1", "created_at": "2026-01-05"},
                ],
            }
        )
        documents = list_documents(client, "user-1", limit=2)
        self.assertEqual([doc["id"] for doc in documents], ["c1", "r1"])
        self.assertEqual(
            {doc["document_type"] for doc in documents},
            {"resume", "cover_letter"},
        )

    def test_saved_document_exports_pdf_and_docx_from_database_content(self):
        document = {
            "id": "resume-1",
            "user_id": "user-1",
            "document_type": "resume",
            "title": "A Person Resume",
            "template": "Modern",
            "content": {
                "full_name": "A Person",
                "education": [],
                "experiences": [],
                "projects": [],
            },
        }
        pdf, pdf_name, pdf_mime = download_document("user-1", document, "pdf")
        docx, docx_name, docx_mime = download_document("user-1", document, "docx")
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertTrue(docx.startswith(b"PK"))
        self.assertTrue(pdf_name.endswith(".pdf"))
        self.assertTrue(docx_name.endswith(".docx"))
        self.assertEqual(pdf_mime, "application/pdf")
        self.assertEqual(
            docx_mime,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    def test_download_rejects_another_users_document(self):
        with self.assertRaises(SupabaseOperationError):
            download_document(
                "user-1",
                {
                    "user_id": "user-2",
                    "document_type": "resume",
                    "content": {"full_name": "Other Person"},
                    "template": "Modern",
                },
                "pdf",
            )

    def test_document_delete_is_scoped_to_user_id(self):
        filters = []

        class DeleteQuery:
            def delete(self):
                return self

            def eq(self, field, value):
                filters.append((field, value))
                return self

            def execute(self):
                return SimpleNamespace(data=[])

        delete_document(
            SimpleNamespace(table=Mock(return_value=DeleteQuery())),
            "user-1",
            {"id": "resume-1", "user_id": "user-1", "document_type": "resume"},
        )
        self.assertEqual(filters, [("id", "resume-1"), ("user_id", "user-1")])


if __name__ == "__main__":
    unittest.main()
