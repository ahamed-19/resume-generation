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
    download_document,
    list_documents,
    save_document,
)
from modules.profile_manager import (
    ensure_user_profile,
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

    def execute(self):
        rows = [
            row
            for row in self.rows
            if all(row.get(field) == value for field, value in self.filters)
        ]
        return SimpleNamespace(
            data=None if self.head else rows,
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
    def test_first_login_creates_profile_using_authenticated_user_uuid(self):
        class ProfileTable:
            def __init__(self):
                self.rows = []
                self.filters = []
                self.inserted = []

            def select(self, *_args):
                return self

            def eq(self, field, value):
                self.filters.append((field, value))
                return self

            def maybe_single(self):
                return self

            def single(self):
                return self

            def limit(self, _limit):
                return self

            def upsert(self, row, **kwargs):
                self.inserted.append((row, kwargs))
                if not any(existing["id"] == row["id"] for existing in self.rows):
                    self.rows.append(dict(row))
                return self

            def execute(self):
                row = next(
                    (
                        item
                        for item in self.rows
                        if all(item.get(key) == value for key, value in self.filters)
                    ),
                    None,
                )
                self.filters = []
                return SimpleNamespace(data=row)

        table = ProfileTable()
        client = SimpleNamespace(table=Mock(return_value=table))

        profile = ensure_user_profile(
            client,
            "auth-user-uuid",
            full_name="A Person",
            email="person@example.com",
        )

        self.assertEqual(profile["id"], "auth-user-uuid")
        self.assertEqual(profile["user_id"], "auth-user-uuid")
        self.assertEqual(profile["full_name"], "A Person")
        self.assertEqual(profile["email"], "person@example.com")
        self.assertEqual(len(table.rows), 1)
        self.assertEqual(table.inserted[0][1], {
            "on_conflict": "id",
            "ignore_duplicates": True,
        })

    def test_existing_account_profile_is_loaded_without_a_duplicate(self):
        class ProfileTable:
            def __init__(self):
                self.rows = [{
                    "id": "auth-user-uuid",
                    "user_id": "auth-user-uuid",
                    "full_name": "Saved Name",
                    "email": "saved@example.com",
                    "profile_data": {"location": "Saved location"},
                }]
                self.filters = []
                self.upsert_calls = 0

            def select(self, *_args):
                return self

            def eq(self, field, value):
                self.filters.append((field, value))
                return self

            def maybe_single(self):
                return self

            def execute(self):
                row = next(
                    item
                    for item in self.rows
                    if all(item.get(key) == value for key, value in self.filters)
                )
                self.filters = []
                return SimpleNamespace(data=row)

            def upsert(self, *_args, **_kwargs):
                self.upsert_calls += 1
                return self

        table = ProfileTable()
        profile = ensure_user_profile(
            SimpleNamespace(table=Mock(return_value=table)),
            "auth-user-uuid",
            full_name="Changed Auth Name",
            email="changed@example.com",
        )

        self.assertEqual(profile["full_name"], "Saved Name")
        self.assertEqual(profile["location"], "Saved location")
        self.assertEqual(table.upsert_calls, 0)

    def test_existing_owned_profile_with_legacy_id_prevents_duplicate_creation(self):
        class ProfileTable:
            def __init__(self):
                self.rows = [{
                    "id": "older-profile-id",
                    "user_id": "auth-user-uuid",
                    "full_name": "Saved Name",
                    "email": "saved@example.com",
                }]
                self.filters = []
                self.upsert_calls = 0

            def select(self, *_args):
                return self

            def eq(self, field, value):
                self.filters.append((field, value))
                return self

            def maybe_single(self):
                return self

            def limit(self, _limit):
                return self

            def upsert(self, *_args, **_kwargs):
                self.upsert_calls += 1
                return self

            def execute(self):
                rows = [
                    item
                    for item in self.rows
                    if all(item.get(key) == value for key, value in self.filters)
                ]
                self.filters = []
                return SimpleNamespace(data=rows)

        table = ProfileTable()
        profile = ensure_user_profile(
            SimpleNamespace(table=Mock(return_value=table)),
            "auth-user-uuid",
            full_name="New Auth Name",
            email="new@example.com",
        )

        self.assertEqual(profile["id"], "older-profile-id")
        self.assertEqual(table.upsert_calls, 0)

    def test_profile_queries_are_scoped_to_the_current_user(self):
        client = FakeDatabaseClient(
            {
                "profiles": [
                    {"id": "p1", "user_id": "user-1"},
                    {"id": "p2", "user_id": "user-2"},
                ]
            }
        )

        profiles = list_profiles(client, "user-1")

        self.assertEqual([profile["id"] for profile in profiles], ["p1"])
        self.assertIn(("user_id", "user-1"), client.queries[0][1].filters)

    def test_resume_profile_removes_database_identity_fields(self):
        profile = profile_to_resume(
            {
                "id": "profile-id",
                "user_id": "private-user-id",
                "created_at": "timestamp",
                "full_name": "A Person",
                "experiences": [
                    {
                        "id": "row-id",
                        "user_id": "private-user-id",
                        "profile_id": "profile-id",
                        "created_at": "timestamp",
                        "company": "Example",
                    }
                ],
            }
        )

        self.assertNotIn("id", profile)
        self.assertNotIn("user_id", profile)
        self.assertEqual(profile["experiences"], [{"company": "Example"}])

    def test_profile_save_does_not_trust_a_supplied_user_id(self):
        upsert_builder = SimpleNamespace(
            execute=Mock(return_value=SimpleNamespace(data=[{"id": "profile-1"}]))
        )
        upsert = Mock(return_value=upsert_builder)
        client = SimpleNamespace(
            table=Mock(return_value=SimpleNamespace(upsert=upsert))
        )
        profile = {
            "id": None,
            "user_id": "attacker-controlled",
            "full_name": "A Person",
            "email": "person@example.com",
            "education": [],
        }

        profile_id = save_profile(client, "authenticated-user", profile)
        payload = upsert.call_args.args[0]
        self.assertEqual(profile_id, "profile-1")
        self.assertEqual(payload["user_id"], "authenticated-user")
        self.assertEqual(payload["profile_data"]["education"], [])
        self.assertNotEqual(payload["user_id"], "attacker-controlled")

    def test_dashboard_counts_only_records_owned_by_user_and_handles_empty_tables(self):
        client = FakeDatabaseClient(
            {
                "profiles": [
                    {"id": "p1", "user_id": "user-1"},
                    {"id": "p2", "user_id": "user-2"},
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
        self.assertTrue(
            all(
                ("user_id", "user-1") in query.filters
                for _, query in client.queries
            )
        )

    def test_dashboard_returns_zero_for_empty_tables(self):
        client = FakeDatabaseClient(
            {"profiles": [], "resumes": [], "cover_letters": []}
        )
        self.assertEqual(
            dashboard_statistics(client, "new-user"),
            {"profiles": 0, "resumes": 0, "cover_letters": 0, "documents": 0},
        )

    def test_saved_documents_use_resumes_and_cover_letters_tables(self):
        bucket = SimpleNamespace(upload=Mock(return_value={}), remove=Mock())
        storage = SimpleNamespace(from_=Mock(return_value=bucket))
        tables = []

        class InsertQuery:
            def __init__(self, table_name):
                self.table_name = table_name

            def insert(self, record):
                tables.append((self.table_name, record))
                return self

            def execute(self):
                return SimpleNamespace(data=[tables[-1][1]])

        client = SimpleNamespace(
            storage=storage,
            table=Mock(side_effect=InsertQuery),
        )
        for kind, filename, mime in (
            ("resume", "resume.pdf", "application/pdf"),
            (
                "cover_letter",
                "letter.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
        ):
            save_document(
                client,
                "user-1",
                profile_id="user-1",
                document_type=kind,
                title="Saved file",
                file_name=filename,
                mime_type=mime,
                template_name="Modern" if kind == "resume" else "",
                content=b"document",
            )
        self.assertEqual(
            [table for table, _ in tables],
            ["resumes", "cover_letters"],
        )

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

    def test_download_rejects_another_users_file_before_storage_access(self):
        storage = SimpleNamespace(from_=Mock())
        client = SimpleNamespace(storage=storage)
        with self.assertRaises(SupabaseOperationError):
            download_document(
                client,
                "user-1",
                {"user_id": "user-1", "storage_path": "user-2/document/file.pdf"},
            )
        storage.from_.assert_not_called()

    def test_document_upload_records_generation_and_rejects_path_segments(self):
        rows = []
        bucket = SimpleNamespace(upload=Mock(return_value={}), remove=Mock())
        storage = SimpleNamespace(from_=Mock(return_value=bucket))

        class InsertQuery:
            def __init__(self, record):
                self.record = record

            def execute(self):
                rows.append(self.record)
                return SimpleNamespace(data=[self.record])

        client = SimpleNamespace(
            storage=storage,
            table=Mock(side_effect=lambda _name: SimpleNamespace(insert=InsertQuery)),
        )
        saved = save_document(
            client,
            "user-1",
            profile_id="profile-1",
            document_type="resume",
            title="Resume",
            file_name="resume.pdf",
            mime_type="application/pdf",
            template_name="Modern",
            content=b"%PDF",
            generation_id="generation-1",
        )

        self.assertEqual(saved["generation_id"], "generation-1")
        self.assertTrue(saved["storage_path"].startswith("user-1/"))
        with self.assertRaisesRegex(ValueError, "file name"):
            save_document(
                client,
                "user-1",
                profile_id="profile-1",
                document_type="resume",
                title="Resume",
                file_name="../resume.pdf",
                mime_type="application/pdf",
                template_name="Modern",
                content=b"%PDF",
            )


if __name__ == "__main__":
    unittest.main()
