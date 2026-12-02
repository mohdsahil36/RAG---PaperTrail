from pathlib import Path
import sqlite3
from rag_assistant.models.conversation import ConversationTurn
from rag_assistant.generation.llm_client import summarize_turn, extract_facts
from rag_assistant.storage.queries import (
    GET_USER_BY_EMAIL, CREATE_USER, SAVE_TURN_SUMMARY, GET_TURN_SUMMARIES,
    SAVE_USER_MEMORY, GET_USER_MEMORIES, GET_CONVERSATION_HISTORY,
    APPEND_CONVERSATION_TURN, COUNT_CONVERSATION_TURNS,
    GET_OLDEST_TURNS_FOR_EVICTION, DELETE_OLDEST_TURNS,
    CREATE_AUTH_USERS_TABLE, CREATE_CONVERSATION_HISTORY_TABLE,
    CREATE_USER_MEMORIES_TABLE, CREATE_TURN_SUMMARIES_TABLE,
    ALTER_ADD_PASSWORD_HASH
)

# SQLite file lives next to Chroma data so all persistence is in one place
DB_PATH = Path(__file__).resolve().parents[3] / "data" / "conversations.db"

import uuid as uuid_lib

# Conversation history limits and batching
MAX_HISTORY_TURNS = 10  # Keep last 10 turns (5 Q-A pairs) in conversation_history
SUMMARY_BUFFER_PAIRS = 5  # Number of Q-A pairs to accumulate before batched eviction
SUMMARY_BUFFER_SIZE = SUMMARY_BUFFER_PAIRS * 2  # = 10 turns (5 pairs × 2 turns/pair)
MAX_INJECTED_FACTS = 4  # Max memories to inject into each prompt

def get_user_by_email(email: str) -> tuple[str, str] | None:
    # Look up user_id and password_hash by email
    # Returns (user_id, password_hash) or None if not found
    with sqlite3.connect(DB_PATH) as connection:
        row = connection.execute(GET_USER_BY_EMAIL, (email,)).fetchone()
        return (row[0], row[1]) if row else None

def create_user(email: str, password_hash: str) -> str:
    # Create a new user, return user_id
    user_id = str(uuid_lib.uuid4())
    with sqlite3.connect(DB_PATH) as connection:
        try:
            connection.execute(CREATE_USER, (email, user_id, password_hash))
            return user_id
        except sqlite3.IntegrityError:
            # Race condition: another request created this user; fetch it
            result = get_user_by_email(email)
            return result[0] if result else user_id

def save_turn_summary(user_id: str, summary: str) -> None:
    # Save one batched summary
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(SAVE_TURN_SUMMARY, (user_id, summary))

def get_turn_summaries(user_id: str) -> list[str]:
    # Fetch all summaries stored for this user, newest first
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(GET_TURN_SUMMARIES, (user_id,)).fetchall()
    return [row[0] for row in rows]


def save_user_memory(user_id: str, fact: str) -> None:
    # INSERT one extracted fact — table already created by init_conversation_db
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(SAVE_USER_MEMORY, (user_id, fact))

def get_user_memories(user_id: str) -> list[str]:
    # Fetch all facts stored for this user across all sessions
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(GET_USER_MEMORIES, (user_id,)).fetchall()
    return [row[0] for row in rows]

def init_conversation_db() -> None:
    # Creates all tables once; safe to call on every startup
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(CREATE_AUTH_USERS_TABLE)

        # Migration: add password_hash column if it doesn't exist (for existing tables)
        try:
            connection.execute(ALTER_ADD_PASSWORD_HASH)
        except sqlite3.OperationalError:
            pass  # Column already exists, ignore error

        connection.execute(CREATE_CONVERSATION_HISTORY_TABLE)
        connection.execute(CREATE_USER_MEMORIES_TABLE)
        connection.execute(CREATE_TURN_SUMMARIES_TABLE)


def get_conversation_history(session_id: str) -> list[ConversationTurn]:
    # Fetch turns for this session ordered oldest-first so the model sees them in sequence
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(GET_CONVERSATION_HISTORY, (session_id,)).fetchall()
    return [ConversationTurn(role=row[0], content=row[1]) for row in rows]

def append_conversation_turn(session_id: str, user_id: str, role: str, content: str) -> None:
    with sqlite3.connect(DB_PATH) as connection:
        # Insert first so the count below reflects the new turn
        connection.execute(APPEND_CONVERSATION_TURN, (session_id, role, content))

        # How many turns does this session have after the insert?
        turn_count = connection.execute(COUNT_CONVERSATION_TURNS, (session_id,)).fetchone()[0]

        # Batched eviction: only evict when we have accumulated enough turns to summarize
        # Condition: turn_count exceeds max AND we have at least SUMMARY_BUFFER_SIZE (10) turns to evict
        # This ensures we summarize in batches of 5 Q-A pairs, not incrementally per turn
        if turn_count > MAX_HISTORY_TURNS and (turn_count - MAX_HISTORY_TURNS) >= SUMMARY_BUFFER_SIZE:
            # Fetch the oldest turns that are about to be deleted
            # Deletes exactly (turn_count - MAX_HISTORY_TURNS) turns to bring history back to MAX
            # ORDER BY id ASC = oldest first; LIMIT = how many exceed the cap
            rows_to_delete = connection.execute(
                GET_OLDEST_TURNS_FOR_EVICTION,
                (session_id, turn_count - MAX_HISTORY_TURNS)
            ).fetchall()
            # row[0] = role (first selected column), row[1] = content (second selected column)
            old_turns = [ConversationTurn(role=row[0], content=row[1]) for row in rows_to_delete]
            # Summarize turns before deleting — once deleted the turns are gone
            # Wrap in try/except so memory errors never block the response
            try:
                summary = summarize_turn(old_turns)
                if summary and summary != "":
                    save_user_memory(user_id, summary)
                elif summary == "":
                    # Fallback: if summarization returns empty, extract and save individual facts
                    facts = extract_facts(old_turns)
                    for fact in facts:
                        save_user_memory(user_id, fact)
            except Exception:
                pass  # Memory extraction fails silently — never blocks the answer

            # Delete the oldest turns now that facts are saved
            connection.execute(DELETE_OLDEST_TURNS, (session_id, session_id, MAX_HISTORY_TURNS))
