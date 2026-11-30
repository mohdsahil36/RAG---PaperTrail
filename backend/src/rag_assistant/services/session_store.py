from pathlib import Path
import sqlite3
from rag_assistant.models.conversation import ConversationTurn
from rag_assistant.generation.llm_client import extract_facts

# SQLite file lives next to Chroma data so all persistence is in one place
DB_PATH = Path(__file__).resolve().parents[3] / "data" / "conversations.db"

MAX_HISTORY_TURNS = 10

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
            "SELECT fact FROM user_memories WHERE user_id = ?", (user_id,)
        ).fetchall()
    return [row[0] for row in rows]

def init_conversation_db() -> None:
    # Creates both tables once; safe to call on every startup
    with sqlite3.connect(DB_PATH) as connection:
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


def get_conversation_history(session_id: str) -> list[ConversationTurn]:
    # Fetch turns for this session ordered oldest-first so the model sees them in sequence
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(
            "SELECT role, content FROM conversation_history WHERE session_id = ? ORDER BY created_at",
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
            # ORDER BY created_at ASC = oldest first; LIMIT = how many exceed the cap
            rows_to_delete = connection.execute(
                "SELECT role, content FROM conversation_history WHERE session_id = ? ORDER BY created_at ASC LIMIT ?",
                (session_id, turn_count - MAX_HISTORY_TURNS)
            ).fetchall()
            # row[0] = role (first selected column), row[1] = content (second selected column)
            old_turns = [ConversationTurn(role=row[0], content=row[1]) for row in rows_to_delete]
            # Extract facts before deleting — once deleted the turns are gone
            facts = extract_facts(old_turns)
            for fact in facts:
                save_user_memory(user_id, fact)

            # Delete the oldest turns now that facts are saved
            connection.execute(
                """DELETE FROM conversation_history WHERE id IN (
                    SELECT id FROM conversation_history WHERE session_id = ?
                    ORDER BY created_at ASC
                    LIMIT MAX(0, (SELECT COUNT(*) FROM conversation_history WHERE session_id = ?) - ?)
                )""",
                (session_id, session_id, MAX_HISTORY_TURNS)
            )
