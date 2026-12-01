from pathlib import Path
import sqlite3
from rag_assistant.models.conversation import ConversationTurn
from rag_assistant.generation.llm_client import extract_facts, summarize_facts

# SQLite file lives next to Chroma data so all persistence is in one place
DB_PATH = Path(__file__).resolve().parents[3] / "data" / "conversations.db"

import uuid as uuid_lib

MAX_HISTORY_TURNS = 10
SUMMARY_BUFFER_SIZE = 5
MAX_INJECTED_FACTS = 4

def get_user_by_email(email: str) -> tuple[str, str] | None:
    # Look up user_id and password_hash by email
    # Returns (user_id, password_hash) or None if not found
    with sqlite3.connect(DB_PATH) as connection:
        row = connection.execute(
            "SELECT user_id, password_hash FROM auth_users WHERE email = ?", (email,)
        ).fetchone()
        return (row[0], row[1]) if row else None

def create_user(email: str, password_hash: str) -> str:
    # Create a new user, return user_id
    user_id = str(uuid_lib.uuid4())
    with sqlite3.connect(DB_PATH) as connection:
        try:
            connection.execute(
                "INSERT INTO auth_users (email, user_id, password_hash) VALUES (?, ?, ?)",
                (email, user_id, password_hash)
            )
            return user_id
        except sqlite3.IntegrityError:
            # Race condition: another request created this user; fetch it
            result = get_user_by_email(email)
            return result[0] if result else user_id

def save_turn_summary(user_id: str, summary: str) -> None:
    # Save one batched summary
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            "INSERT INTO turn_summaries (user_id, summary) VALUES (?, ?)",
            (user_id, summary)
        )

def get_turn_summaries(user_id: str) -> list[str]:
    # Fetch all summaries stored for this user, newest first
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(
            "SELECT summary FROM turn_summaries WHERE user_id = ? ORDER BY id DESC", (user_id,)
        ).fetchall()
    return [row[0] for row in rows]


def save_user_memory(user_id: str, fact: str) -> None:
    # INSERT one extracted fact — table already created by init_conversation_db
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            "INSERT INTO user_memories (user_id, fact) VALUES (?, ?)",
            (user_id, fact)
        )

def get_user_memories(user_id: str) -> list[str]:
    # Fetch all facts stored for this user across all sessions
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(
            "SELECT fact FROM user_memories WHERE user_id = ? ORDER BY id DESC", (user_id,)
        ).fetchall()
    return [row[0] for row in rows]

def init_conversation_db() -> None:
    # Creates all tables once; safe to call on every startup
    with sqlite3.connect(DB_PATH) as connection:
        # Auth: maps email to persistent user_id with password hash
        connection.execute("""CREATE TABLE IF NOT EXISTS auth_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            user_id TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")

        # Migration: add password_hash column if it doesn't exist (for existing tables)
        try:
            connection.execute("ALTER TABLE auth_users ADD COLUMN password_hash TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists, ignore error
        # Short-lived: stores raw turns for the current session, trimmed to MAX_HISTORY_TURNS
        connection.execute("""CREATE TABLE IF NOT EXISTS conversation_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        # Permanent: stores facts extracted about a user across all their sessions, never trimmed
        connection.execute("""CREATE TABLE IF NOT EXISTS user_memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            fact TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        # Permanent: stores summaries of batched turns (5+ at a time) per user, never trimmed
        connection.execute("""CREATE TABLE IF NOT EXISTS turn_summaries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            summary TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")


def get_conversation_history(session_id: str) -> list[ConversationTurn]:
    # Fetch turns for this session ordered oldest-first so the model sees them in sequence
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(
            "SELECT role, content FROM conversation_history WHERE session_id = ? ORDER BY id ASC",
            (session_id,)
        ).fetchall()
    return [ConversationTurn(role=row[0], content=row[1]) for row in rows]

def append_conversation_turn(session_id: str, user_id: str, role: str, content: str) -> None:
    with sqlite3.connect(DB_PATH) as connection:
        # Insert first so the count below reflects the new turn
        connection.execute(
            "INSERT INTO conversation_history (session_id, role, content) VALUES (?, ?, ?)",
            (session_id, role, content)
        )
        # How many turns does this session have after the insert?
        turn_count = connection.execute(
            "SELECT COUNT(*) FROM conversation_history WHERE session_id = ?", (session_id,)
        ).fetchone()[0]

        if turn_count > MAX_HISTORY_TURNS:
            # Fetch the oldest turns that are about to be deleted
            # ORDER BY id ASC = oldest first; LIMIT = how many exceed the cap
            rows_to_delete = connection.execute(
                "SELECT role, content FROM conversation_history WHERE session_id = ? ORDER BY id ASC LIMIT ?",
                (session_id, turn_count - MAX_HISTORY_TURNS)
            ).fetchall()
            # row[0] = role (first selected column), row[1] = content (second selected column)
            old_turns = [ConversationTurn(role=row[0], content=row[1]) for row in rows_to_delete]
            # Extract facts before deleting — once deleted the turns are gone
            # Wrap in try/except so memory errors never block the response
            try:
                facts = extract_facts(old_turns)
                if len(facts)>=SUMMARY_BUFFER_SIZE: # if the length of the facts is greater than 5 so we summarize it
                    summary=summarize_facts(facts)
                    if summary:
                        save_turn_summary(user_id,summary)
                    else:
                        for fact in facts:
                            save_user_memory(user_id, fact)
                else: # otherwise keep them singlular for now
                    for fact in facts:
                        save_user_memory(user_id, fact)
            except Exception:
                pass  # Memory extraction fails silently — never blocks the answer

            # Delete the oldest turns now that facts are saved
            connection.execute(
                """DELETE FROM conversation_history WHERE id IN (
                    SELECT id FROM conversation_history WHERE session_id = ?
                    ORDER BY id ASC
                    LIMIT MAX(0, (SELECT COUNT(*) FROM conversation_history WHERE session_id = ?) - ?)
                )""",
                (session_id, session_id, MAX_HISTORY_TURNS)
            )
