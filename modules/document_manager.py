"""User-scoped resume and cover-letter records using the existing table schemas."""

import json
import re
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app_utils.docx_export import build_resume_docx, build_text_docx
from app_utils.pdf_export import build_resume_pdf, build_text_pdf
from app_utils.validation import sanitize_text
from modules.database import SupabaseOperationError, require_success
from resume_templates import TEMPLATES


DOCUMENT_TABLES = {
    "resume": "resumes",
    "cover_letter": "cover_letters",
}
EXPORT_FORMATS = {
    "pdf": (
        "application/pdf",
        ".pdf",
    ),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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
    document_type: str,
    title: str,
    content: dict[str, Any] | str,
    template: str = "",
) -> dict[str, Any]:
    """Persist document content in its established table representation."""
    if document_type not in DOCUMENT_TABLES:
        raise ValueError("Unsupported document type.")
    title = sanitize_text(title, 200)
    if not title:
        raise ValueError("Document title is required.")

    record: dict[str, Any] = {
        "user_id": user_id,
        "title": title,
        "created_at": _now_iso(),
    }
    if document_type == "resume":
        if not isinstance(content, dict) or not content:
            raise ValueError("Resume content must be a non-empty object.")
        try:
            json.dumps(content, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Resume content must contain valid JSON data.") from exc
        if template not in TEMPLATES:
            raise ValueError("Select a supported resume template.")
        record.update({"content": content, "template": template, "updated_at": _now_iso()})
    else:
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Cover-letter content is required.")
        record["content"] = content.strip()

    response = require_success(
        f"save {document_type.replace('_', ' ')}",
        lambda: client.table(DOCUMENT_TABLES[document_type])
        .insert(record)
        .execute(),
    )
    if not response.data:
        raise SupabaseOperationError("Supabase did not confirm the document save.")
    return response.data[0]


def download_document(
    user_id: str,
    document: dict[str, Any],
    file_format: str,
) -> tuple[bytes, str, str]:
    """Render a saved record to PDF or DOCX without persisting binary files."""
    if document.get("user_id") != user_id:
        raise SupabaseOperationError("The requested document is not available.")
    document_type = document.get("document_type")
    if document_type not in DOCUMENT_TABLES:
        raise SupabaseOperationError("The requested document is not available.")
    if file_format not in EXPORT_FORMATS:
        raise ValueError("Choose PDF or DOCX.")

    content = document.get("content")
    if document_type == "resume":
        template = document.get("template") or "Modern"
        if template not in TEMPLATES or not isinstance(content, dict):
            raise SupabaseOperationError("The saved resume content is invalid.")
        if file_format == "pdf":
            data = build_resume_pdf(content, template)
        else:
            data = build_resume_docx(content, template)
    else:
        if not isinstance(content, str) or not content.strip():
            raise SupabaseOperationError("The saved cover-letter content is invalid.")
        if file_format == "pdf":
            data = build_text_pdf("Cover Letter", content)
        else:
            data = build_text_docx("Cover Letter", content)

    safe_title = re.sub(
        r"[^A-Za-z0-9_-]+",
        "_",
        sanitize_text(str(document.get("title", "document")), 200),
    ).strip("_") or "document"
    mime_type, extension = EXPORT_FORMATS[file_format]
    return data, f"{safe_title}{extension}", mime_type


def delete_document(client: Client, user_id: str, document: dict[str, Any]) -> None:
    document_type = document.get("document_type")
    if (
        document.get("user_id") != user_id
        or document_type not in DOCUMENT_TABLES
        or not document.get("id")
    ):
        raise SupabaseOperationError("The requested document is not available.")
    require_success(
        "delete document",
        lambda: client.table(DOCUMENT_TABLES[document_type])
        .delete()
        .eq("id", document["id"])
        .eq("user_id", user_id)
        .execute(),
    )


def dashboard_statistics(client: Client, user_id: str) -> dict[str, int]:
    counts = {}
    profile_response = require_success(
        "count profiles",
        lambda: client.table("profiles")
        .select("id", count="exact", head=True)
        .eq("id", user_id)
        .execute(),
    )
    counts["profiles"] = int(profile_response.count or 0)
    for name, table in (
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
