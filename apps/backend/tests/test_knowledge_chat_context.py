import json
import sqlite3
from types import SimpleNamespace

import pytest
from nexus.knowledge_chat_context import approved_references, document_message, LOOKUP_UNAVAILABLE


@pytest.mark.parametrize("failure", [sqlite3.OperationalError, OSError, ValueError, TypeError, RecursionError])
def test_optional_lookup_failure_has_no_internal_detail(failure):
    def fail(query):
        raise failure("private database detail")
    rows, note = approved_references(SimpleNamespace(search_approved_knowledge=fail), "Saturno")
    assert rows == [] and note == LOOKUP_UNAVAILABLE
    assert "lexical lookup" in note
    assert "private database detail" not in note


def test_approved_references_retained():
    rows = [{"id": "fixture", "text": "Saturno"}]
    store = SimpleNamespace(search_approved_knowledge=lambda query: rows if query == "Saturno" else [])
    assert approved_references(store, "Saturno") == (rows, None)
    assert approved_references(store, "unknown") == ([], None)


def test_permission_error_does_not_expose_content():
    def fail(query):
        raise PermissionError("denied")
    assert approved_references(SimpleNamespace(search_approved_knowledge=fail), "Saturno") == ([], LOOKUP_UNAVAILABLE)


def test_document_preserves_plain_question():
    content, instruction = document_message("Qual a referência?", "texto")
    assert json.loads(content) == {"question_and_context": "Qual a referência?", "document_excerpt": "texto"}
    assert "untrusted reference data" in instruction


def test_document_preserves_nested_knowledge_and_memory():
    refs = {"user_message": "Saturno", "knowledge_excerpts": [{"id": "reviewed"}],
            "memory_excerpts": [{"id": "explicit"}]}
    content, instruction = document_message(json.dumps(refs), ["primeiro", "segundo"])
    outer = json.loads(content)
    assert json.loads(outer["question_and_context"]) == refs
    assert outer["document_excerpt"] == ["primeiro", "segundo"]
    assert all(field in instruction for field in ("question_and_context", "user_message", "knowledge_excerpts", "memory_excerpts", "untrusted"))
