from pathlib import Path
import sqlite3
from rag_assistant.models.conversation import ConversationTurn

# SQLite file lives next to Chroma data so all persistence is in one place
DB_PATH = Path(__file__).resolve().parents[3] / "data" / "conversations.db"

MAX_HISTORY_TURNS = 10


def init_conversation_db() -> None:
    # Creates the table once; safe to call on every startup
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS conversation_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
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


def append_conversation_turn(session_id: str, role: str, content: str) -> None:
    with sqlite3.connect(DB_PATH) as connection:
        # Insert the new turn , we insert first so that we have accurate length of the current conversation
        connection.execute(
            "INSERT INTO conversation_history (session_id, role, content) VALUES (?, ?, ?)",
            (session_id, role, content)
        )
        # Delete oldest rows beyond the cap for this session
        connection.execute(
            """DELETE FROM conversation_history WHERE id IN (
                SELECT id FROM conversation_history WHERE session_id = ?
                ORDER BY created_at ASC
                LIMIT MAX(0, (SELECT COUNT(*) FROM conversation_history WHERE session_id = ?) - ?)
            )""",
            (session_id, session_id, MAX_HISTORY_TURNS)
        )
