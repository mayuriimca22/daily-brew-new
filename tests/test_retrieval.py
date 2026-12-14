"""Unit tests for knowledge base loading and keyword-based retrieval."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from chatbot.knowledge_loader import KnowledgeBaseError, load_kb
from chatbot.retrieval import resolve_follow_up, retrieve_relevant_entries


def test_load_kb_includes_five_originals_and_additional_entries() -> None:
    entries = load_kb()
    assert 15 <= len(entries) <= 20

    topics = {entry["topic"] for entry in entries}
    for required_topic in ("storage", "brewing", "health-safety", "orders", "caffeine"):
        assert required_topic in topics

    originals = [e for e in entries if e["metadata"].get("source") == "assignment_original"]
    hypothetical = [e for e in entries if e["metadata"].get("is_hypothetical") is True]
    assert len(originals) == 5
    assert 10 <= len(hypothetical) <= 15


def test_load_kb_raises_on_missing_or_invalid_file(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    with pytest.raises(KnowledgeBaseError):
        load_kb(missing)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(KnowledgeBaseError):
        load_kb(bad_json)

    dup_ids = tmp_path / "dup.json"
    dup_ids.write_text(
        json.dumps([
            {"id": "kb-1", "topic": "storage", "text": "a"},
            {"id": "kb-1", "topic": "brewing", "text": "b"},
        ]),
        encoding="utf-8",
    )
    with pytest.raises(KnowledgeBaseError):
        load_kb(dup_ids)


def test_malformed_keywords_are_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad_keywords.json"
    bad.write_text(
        json.dumps([{"id": "kb-1", "topic": "storage", "text": "text", "keywords": "storage"}]),
        encoding="utf-8",
    )
    with pytest.raises(KnowledgeBaseError):
        load_kb(bad)


def test_retrieval_matches_caffeine_and_storage_entries() -> None:
    entries = load_kb()

    caffeine_hits = retrieve_relevant_entries(
        "How much caffeine is there in a 200 ml cold brew?",
        entries,
    )
    assert caffeine_hits
    assert caffeine_hits[0].entry["id"] == "kb-005"

    storage_hits = retrieve_relevant_entries(
        "Cold brew kitne din tak fridge mein chalega?",
        entries,
    )
    assert storage_hits
    assert storage_hits[0].entry["topic"] == "storage"
    assert storage_hits[0].entry["id"] == "kb-001"


def test_retrieval_supports_multi_topic_queries_and_top_k_cap() -> None:
    entries = load_kb()
    hits = retrieve_relevant_entries(
        "How do I store coffee beans and how much caffeine do beans have?",
        entries,
        top_k=3,
    )
    assert 2 <= len(hits) <= 3
    topics = {hit.entry["topic"] for hit in hits}
    assert "storage" in topics
    assert "caffeine" in topics


def test_retrieval_threshold_excludes_off_topic_and_unknown_queries() -> None:
    entries = load_kb()

    assert retrieve_relevant_entries("Who won the IPL?", entries) == []
    assert (
        retrieve_relevant_entries(
            "Do you have an offline cafe in Bengaluru where I can sit and work?",
            entries,
        )
        == []
    )
