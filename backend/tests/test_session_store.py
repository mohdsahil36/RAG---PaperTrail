import pytest
from pathlib import Path
from unittest import mock
import rag_assistant.services.session_store as store


# tempm db for testing so that our code does not touch the real db and pollute it
@pytest.fixture(autouse=True)
def use_temp_db(tmp_path: Path):
    # redirect DB_PATH to a temp file so tests never touch the real database
    temp_db = tmp_path / "test_conversations.db"
    with mock.patch.object(store, "DB_PATH", temp_db):
        store.init_conversation_db()
        yield


def test_empty_history_for_unknown_session() -> None:
    result = store.get_conversation_history("unknown-session")
    assert result == []


def test_append_and_retrieve_turn() -> None:
    store.append_conversation_turn("session-1", "user-1", "user", "What is the leave policy?")
    history = store.get_conversation_history("session-1")
    assert len(history) == 1
    assert history[0]["role"] == "user"
    assert history[0]["content"] == "What is the leave policy?"


def test_trim_at_cap() -> None:
    for i in range(11):
        store.append_conversation_turn("session-2", "user-1", "user", f"message {i}")
    history = store.get_conversation_history("session-2")
    assert len(history) == 10
    # oldest turn (message 0) should be gone
    assert history[0]["content"] == "message 1"


def test_persistence_across_calls() -> None:
    store.append_conversation_turn("session-3", "user-1", "assistant", "Here is the answer.")
    # simulate a second call without reinitialising — same DB file, same patched path
    history = store.get_conversation_history("session-3")
    assert len(history) == 1
    assert history[0]["role"] == "assistant"
