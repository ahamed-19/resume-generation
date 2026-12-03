"""Private Supabase Storage documents and user-scoped document metadata."""

import uuid
from typing import Any

from supabase import Client

from modules.database import (
    SupabaseOperationError,
    _log_provider_failure,
    require_success,
)
from app_utils.validation import sanitize_text


DOCUMENT_BUCKET = "resume-documents"
DOCUMENT_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
DOCUMENT_TABLES = {
    "resume": "resumes",
    "cover_letter": "cover_letters",
}


def list_documents(
    client: Client,
    user_id: str,
    *,
    search: str = "",
    document_type: str = "all",
    limit: int | None = None,
) -> list[dict[str, Any]]:
    selected_types = (
        [document_type]
        if document_type in DOCUMENT_TABLES
        else list(DOCUMENT_TABLES)
    )
    documents = []
    for selected_type in selected_types:
        query = (
            client.table(DOCUMENT_TABLES[selected_type])
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
        )
        if search.strip():
            query = query.ilike("title", f"%{search.strip()}%")
        if limit:
            query = query.limit(limit)
        response = require_success(
            f"load {selected_type.replace('_', ' ')} documents",
            query.execute,
        )
        documents.extend(
            {**record, "document_type": selected_type}
            for record in response.data or []
        )
    documents.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return documents[:limit] if limit else documents


def save_document(
    client: Client,
    user_id: str,
    *,
    profile_id: str | None,
    document_type: str,
    title: str,
    file_name: str,
    mime_type: str,
    template_name: str,
    content: bytes,
    generation_id: str | None = None,
) -> dict[str, Any]:
    if document_type not in {"resume", "cover_letter"}:
        raise ValueError("Unsupported document type.")
    if mime_type not in DOCUMENT_MIME_TYPES:
        raise ValueError("Unsupported document format.")
    file_name = file_name.strip()
    expected_extension = ".pdf" if mime_type == "application/pdf" else ".docx"
    if (
        not file_name
        or len(file_name) > 255
        or file_name in {".", ".."}
        or any(char in file_name for char in ("/", "\\", "\0"))
        or not file_name.lower().endswith(expected_extension)
    ):
        raise ValueError("Invalid document file name.")
    if not isinstance(content, bytes) or not content or len(content) > 10 * 1024 * 1024:
        raise ValueError("Document must be between 1 byte and 10 MB.")
    title = sanitize_text(title, 200)
    template_name = sanitize_text(template_name, 80)
    if not title:
        raise ValueError("Document title is required.")

    document_id = str(uuid.uuid4())
    generation_id = generation_id or str(uuid.uuid4())
    storage_path = f"{user_id}/{document_id}/{file_name}"
    bucket = client.storage.from_(DOCUMENT_BUCKET)
    require_success(
        "upload document",
        lambda: bucket.upload(
            storage_path,
            content,
            {"content-type": mime_type, "upsert": "false"},
        ),
    )
    record = {
        "id": document_id,
        "user_id": user_id,
        "profile_id": profile_id,
        "generation_id": generation_id,
        "title": title,
        "file_name": file_name,
        "mime_type": mime_type,
        "template_name": template_name,
        "storage_path": storage_path,
    }
    try:
        response = client.table(DOCUMENT_TABLES[document_type]).insert(record).execute()
    except Exception as exc:
        _log_provider_failure(f"save {document_type} metadata", exc)
        try:
            bucket.remove([storage_path])
        except Exception as cleanup_error:
            _log_provider_failure("clean up failed document upload", cleanup_error)
            raise SupabaseOperationError(
                "The document record failed to save and its uploaded file could not be cleaned up."
            ) from cleanup_error
        raise SupabaseOperationError("Could not save document details.") from exc
    if not response.data:
        try:
            bucket.remove([storage_path])
        except Exception as cleanup_error:
            _log_provider_failure("clean up unconfirmed document upload", cleanup_error)
            raise SupabaseOperationError(
                "Supabase did not confirm the document save and its uploaded file could not be cleaned up."
            ) from cleanup_error
        raise SupabaseOperationError("Supabase did not confirm the document save.")
    return response.data[0]


def download_document(
    client: Client,
    user_id: str,
    document: dict[str, Any],
) -> bytes:
    if document.get("user_id") != user_id:
        raise SupabaseOperationError("The requested document is not available.")
    if not document.get("storage_path", "").startswith(f"{user_id}/"):
        raise SupabaseOperationError("The requested document is not available.")
    data = require_success(
        "download document",
        lambda: client.storage.from_(DOCUMENT_BUCKET).download(document["storage_path"]),
    )
    if not isinstance(data, bytes):
        raise SupabaseOperationError("Supabase returned an invalid document.")
    return data


def delete_document(client: Client, user_id: str, document: dict[str, Any]) -> None:
    if (
        document.get("user_id") != user_id
        or not document.get("storage_path", "").startswith(f"{user_id}/")
    ):
        raise SupabaseOperationError("The requested document is not available.")
    require_success(
        "delete document file",
        lambda: client.storage.from_(DOCUMENT_BUCKET).remove(
            [document["storage_path"]]
        ),
    )
    require_success(
        "delete document record",
        lambda: client.table(DOCUMENT_TABLES[document["document_type"]])
        .delete()
        .eq("id", document["id"])
        .eq("user_id", user_id)
        .execute(),
    )


def dashboard_statistics(client: Client, user_id: str) -> dict[str, int]:
    counts = {}
    for name, table in (
        ("profiles", "profiles"),
        ("resumes", "resumes"),
        ("cover_letters", "cover_letters"),
    ):
        response = require_success(
            f"count {name}",
            lambda table=table: client.table(table)
            .select("id", count="exact", head=True)
            .eq("user_id", user_id)
            .execute(),
        )
        counts[name] = int(response.count or 0)
    counts["documents"] = counts["resumes"] + counts["cover_letters"]
    return counts
