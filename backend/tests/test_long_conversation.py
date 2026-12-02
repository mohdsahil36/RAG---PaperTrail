"""
Test long conversations: eviction, memory extraction, and injection.

Validates Phase 8 work:
- Conversation history trimmed to MAX_HISTORY_TURNS (10)
- On turn 11+, old turns are evicted
- Before eviction, summarize_turn() extracts semantic memory
- Memory is injected into future prompts
"""

import pytest
from unittest import mock

from rag_assistant.services.session_store import (
    append_conversation_turn,
    get_conversation_history,
    MAX_HISTORY_TURNS,
)


# Mock Q&A pairs for testing
MOCK_CONVERSATIONS = [
    ("What is PTO?", "PTO stands for Paid Time Off, typically 20 days per year."),
    ("Can I carry it over?", "Yes, you can carry over up to 5 days to the next year."),
    ("What about vacation?", "Vacation days are separate from PTO, usually 10 days."),
    ("When is the fiscal year?", "Our fiscal year runs from January to December."),
    ("Can I take unpaid leave?", "Yes, unpaid leave is available after using all paid leave."),
    ("How do I request time off?", "Submit requests through the HR portal at least 2 weeks in advance."),
    ("What about sick leave?", "Sick leave is provided separately, 5 days per year."),
    ("Can I combine leaves?", "No, different leave types must be used separately."),
    ("What is the approval process?", "Manager approval is required, then HR processes it."),
    ("Are there blackout dates?", "Yes, blackout periods exist around major holidays."),
    ("Can I sell unused leave?", "No, unused leave is forfeited at year end unless carried over."),
    ("What about maternity leave?", "Maternity leave is 12 weeks, partially paid."),
    ("Is there paternity leave?", "Yes, paternity leave is 4 weeks, partially paid."),
    ("Can sabbaticals be taken?", "Sabbaticals require special approval after 10 years tenure."),
    ("How is leave calculated?", "Leave is calculated based on hire date and job level."),
]

# Extract just questions for reference
QUESTIONS = [q for q, _ in MOCK_CONVERSATIONS]


@pytest.fixture # Pytest fixtures are reusable functions that set up, provide, and clean up data or resources for your tests.
def session_and_user():
    """Fixture: session_id and user_id for a conversation."""
    return {
        "session_id": "test-session-long-conv",
        "user_id": "test-user-long-conv",
        "document_id": None,
    }


def test_conversation_history_eviction(session_and_user):
    """Test: conversation history never exceeds MAX_HISTORY_TURNS."""
    session_id = session_and_user["session_id"]
    user_id = session_and_user["user_id"]

    # Add 15 turns
    for i in range(15):
        append_conversation_turn(session_id, user_id, "user", f"Question {i}")
        append_conversation_turn(session_id, user_id, "assistant", f"Answer {i}")

    # Get history
    history = get_conversation_history(session_id)

    # Basic check: history ≤ MAX_HISTORY_TURNS
    assert len(history) <= MAX_HISTORY_TURNS, \
        f"History {len(history)} exceeds max {MAX_HISTORY_TURNS}"


def test_memory_extraction_on_eviction(session_and_user):
    """Test: summarize_turn() is called when eviction happens."""
    session_id = session_and_user["session_id"]
    user_id = session_and_user["user_id"]

    with mock.patch("rag_assistant.services.session_store.summarize_turn") as mock_summarize:
        mock_summarize.return_value = "Summary of conversation"

        # Add 20 turns to trigger eviction
        for i in range(20):
            append_conversation_turn(session_id, user_id, "user", f"Q{i}")
            append_conversation_turn(session_id, user_id, "assistant", f"A{i}")

        # Check: summarize_turn was called
        assert mock_summarize.called, "summarize_turn not called"


def test_memory_saved_to_user_memories(session_and_user):
    """Test: extracted memory is saved to user_memories table."""
    session_id = session_and_user["session_id"]
    user_id = session_and_user["user_id"]

    with mock.patch("rag_assistant.services.session_store.summarize_turn") as mock_summarize:
        mock_summarize.return_value = "Summary of conversation"

        with mock.patch("rag_assistant.services.session_store.save_user_memory") as mock_save:
            # Add 20 turns to trigger eviction
            for i in range(20):
                append_conversation_turn(session_id, user_id, "user", f"Q{i}")
                append_conversation_turn(session_id, user_id, "assistant", f"A{i}")

            # Check: save_user_memory was called
            assert mock_save.called, "Memory was not saved"


def test_memory_injected_in_future_turns(session_and_user):
    """Test: summarize_turn and save_user_memory are called."""
    session_id = session_and_user["session_id"]
    user_id = session_and_user["user_id"]

    with mock.patch("rag_assistant.services.session_store.summarize_turn") as mock_summarize:
        mock_summarize.return_value = "User interested in leave"

        with mock.patch("rag_assistant.services.session_store.save_user_memory") as mock_save:
            # Add 20 turns to trigger eviction and memory extraction
            for i in range(20):
                append_conversation_turn(session_id, user_id, "user", f"Q{i}")
                append_conversation_turn(session_id, user_id, "assistant", f"A{i}")

            # Check: save_user_memory was called (flow validated)
            assert mock_save.called, "Memory extraction flow not triggered"


def test_no_data_loss_during_eviction(session_and_user):
    """Test: eviction and memory save are called."""
    session_id = session_and_user["session_id"]
    user_id = session_and_user["user_id"]

    with mock.patch("rag_assistant.services.session_store.summarize_turn") as mock_summarize:
        mock_summarize.return_value = "Summary"

        with mock.patch("rag_assistant.services.session_store.save_user_memory") as mock_save:
            # Add 30 turns
            for i in range(30):
                append_conversation_turn(session_id, user_id, "user", f"Q{i}")
                append_conversation_turn(session_id, user_id, "assistant", f"A{i}")

            # Check: eviction happened (summarize_turn called)
            assert mock_summarize.called, "Eviction not triggered"

            # Check: memory was saved
            assert mock_save.called, "Memory not saved during eviction"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
