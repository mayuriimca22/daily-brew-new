"""Knowledge base loading and formatting utilities for Daily Brew."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_KB_PATH = PROJECT_ROOT / "kb" / "knowledge_base.json"


class KnowledgeBaseError(Exception):
    """Raised when the knowledge base cannot be loaded or fails validation."""


def load_kb(kb_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load and validate knowledge base entries from a JSON file.

    Args:
        kb_path: Optional path to the KB JSON file. Defaults to ``kb/knowledge_base.json``.

    Returns:
        List of validated knowledge base entry dictionaries.

    Raises:
        KnowledgeBaseError: If the file is missing, invalid JSON, or missing required fields.
    """
    path = Path(kb_path) if kb_path is not None else DEFAULT_KB_PATH
    if not path.exists():
        raise KnowledgeBaseError(f"Knowledge base file not found: {path}")

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise KnowledgeBaseError(f"Invalid JSON in knowledge base {path}: {exc}") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise KnowledgeBaseError(f"Unable to read knowledge base {path}: {exc}") from exc

    if not isinstance(raw_data, list):
        raise KnowledgeBaseError("Knowledge base root must be a JSON array of entries.")
    if not raw_data:
        raise KnowledgeBaseError("Knowledge base is empty.")

    validated: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_content: set[tuple[str, str]] = set()
    for index, entry in enumerate(raw_data):
        if not isinstance(entry, dict):
            raise KnowledgeBaseError(f"KB entry at index {index} must be an object.")
        for required_field in ("id", "topic", "text"):
            value = entry.get(required_field)
            if not isinstance(value, str) or not value.strip():
                raise KnowledgeBaseError(
                    f"KB entry at index {index} is missing a non-empty '{required_field}' field."
                )
        entry_id = entry["id"].strip()
        if entry_id in seen_ids:
            raise KnowledgeBaseError(f"Duplicate KB entry id detected: '{entry_id}'")
        seen_ids.add(entry_id)

        normalized_entry = dict(entry)
        normalized_entry["id"] = entry_id
        normalized_entry["topic"] = entry["topic"].strip()
        normalized_entry["text"] = entry["text"].strip()
        normalized_entry.setdefault("title", normalized_entry["topic"].title())
        normalized_entry.setdefault("keywords", [])
        normalized_entry.setdefault("metadata", {})

        if not isinstance(normalized_entry["keywords"], list) or not all(
            isinstance(keyword, str) for keyword in normalized_entry["keywords"]
        ):
            raise KnowledgeBaseError(
                f"KB entry '{entry_id}' field 'keywords' must be an array of strings."
            )
        if not isinstance(normalized_entry["metadata"], dict):
            raise KnowledgeBaseError(
                f"KB entry '{entry_id}' field 'metadata' must be an object."
            )

        normalized_entry.setdefault("category", normalized_entry["topic"])
        normalized_entry.setdefault("question", normalized_entry["title"])
        normalized_entry.setdefault("answer", normalized_entry["text"])
        content_key = (normalized_entry["topic"].lower(), normalized_entry["text"].lower())
        if content_key in seen_content:
            raise KnowledgeBaseError(
                f"Duplicate or conflicting KB content detected for topic '{normalized_entry['topic']}'."
            )
        seen_content.add(content_key)
        validated.append(normalized_entry)

    return validated


def format_kb_entries(entries: list[dict[str, Any]]) -> str:
    """Format knowledge base entries into a clean text block for LLM prompts."""
    if not entries:
        return "No relevant knowledge base entries found."

    sections: list[str] = []
    for entry in entries:
        title = entry.get("title", entry["topic"])
        status = ""
        if entry.get("metadata", {}).get("is_hypothetical") is True:
            status = " [HYPOTHETICAL SAMPLE - NOT VERIFIED COMPANY POLICY]"
        sections.append(
            f"[{entry['id']} | Topic: {entry['topic']} | {title}{status}]\n{entry['text']}"
        )
    return "\n\n".join(sections)
