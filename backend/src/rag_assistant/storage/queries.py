# SQL queries for conversation and user data persistence

# Auth queries
GET_USER_BY_EMAIL = "SELECT user_id, password_hash FROM auth_users WHERE email = ?"
CREATE_USER = "INSERT INTO auth_users (email, user_id, password_hash) VALUES (?, ?, ?)"

# Turn summaries queries
SAVE_TURN_SUMMARY = "INSERT INTO turn_summaries (user_id, summary) VALUES (?, ?)"
GET_TURN_SUMMARIES = "SELECT summary FROM turn_summaries WHERE user_id = ? ORDER BY id DESC"

# User memories queries
SAVE_USER_MEMORY = "INSERT INTO user_memories (user_id, fact) VALUES (?, ?)"
GET_USER_MEMORIES = "SELECT fact FROM user_memories WHERE user_id = ? ORDER BY id DESC"

# Conversation history queries
GET_CONVERSATION_HISTORY = "SELECT role, content FROM conversation_history WHERE session_id = ? ORDER BY id ASC"
APPEND_CONVERSATION_TURN = "INSERT INTO conversation_history (session_id, role, content) VALUES (?, ?, ?)"
COUNT_CONVERSATION_TURNS = "SELECT COUNT(*) FROM conversation_history WHERE session_id = ?"
GET_OLDEST_TURNS_FOR_EVICTION = "SELECT role, content FROM conversation_history WHERE session_id = ? ORDER BY id ASC LIMIT ?"
DELETE_OLDEST_TURNS = """DELETE FROM conversation_history WHERE id IN (
    SELECT id FROM conversation_history WHERE session_id = ?
    ORDER BY id ASC
    LIMIT MAX(0, (SELECT COUNT(*) FROM conversation_history WHERE session_id = ?) - ?)
)"""

# Table creation queries
CREATE_AUTH_USERS_TABLE = """CREATE TABLE IF NOT EXISTS auth_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    user_id TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)"""

CREATE_CONVERSATION_HISTORY_TABLE = """CREATE TABLE IF NOT EXISTS conversation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)"""

CREATE_USER_MEMORIES_TABLE = """CREATE TABLE IF NOT EXISTS user_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    fact TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)"""

CREATE_TURN_SUMMARIES_TABLE = """CREATE TABLE IF NOT EXISTS turn_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)"""

# Migration queries
ALTER_ADD_PASSWORD_HASH = "ALTER TABLE auth_users ADD COLUMN password_hash TEXT"
