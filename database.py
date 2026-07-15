import sqlite3
import bcrypt
import uuid
from datetime import datetime
from contextlib import contextmanager

import config


@contextmanager
def get_conn():
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create all tables if they do not already exist, and seed the default admin."""
    with get_conn() as conn:
        c = conn.cursor()

        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at TEXT NOT NULL
            );
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                title TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,          -- 'user' or 'assistant'
                content TEXT NOT NULL,
                sources TEXT,                -- JSON string of retrieved KB chunks used
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            );
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                rating TEXT NOT NULL,        -- 'like' or 'dislike'
                created_at TEXT NOT NULL,
                FOREIGN KEY (message_id) REFERENCES messages(id),
                UNIQUE(message_id, user_id)
            );
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS kb_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                category TEXT DEFAULT 'General',
                source_type TEXT DEFAULT 'manual',   -- manual / pdf / url
                created_by INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS kb_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT,
                source_type TEXT,             -- pdf / url
                source_ref TEXT,               -- original filename or URL
                chunk_count INTEGER DEFAULT 0,
                uploaded_by INTEGER,
                created_at TEXT NOT NULL
            );
        """)

        conn.commit()

        # Seed default admin if not present
        c.execute("SELECT * FROM users WHERE username = ?", (config.DEFAULT_ADMIN_USERNAME,))
        if c.fetchone() is None:
            pw_hash = bcrypt.hashpw(config.DEFAULT_ADMIN_PASSWORD.encode(), bcrypt.gensalt()).decode()
            c.execute(
                "INSERT INTO users (username, email, password_hash, role, created_at) VALUES (?,?,?,?,?)",
                (config.DEFAULT_ADMIN_USERNAME, config.DEFAULT_ADMIN_EMAIL, pw_hash, "admin", datetime.utcnow().isoformat())
            )


# ---------------------------------------------------------------------------
# Users / Auth
# ---------------------------------------------------------------------------

def create_user(username, email, password, role="user"):
    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    with get_conn() as conn:
        try:
            conn.execute(
                "INSERT INTO users (username, email, password_hash, role, created_at) VALUES (?,?,?,?,?)",
                (username, email, pw_hash, role, datetime.utcnow().isoformat())
            )
            return True, "Account created successfully."
        except sqlite3.IntegrityError:
            return False, "Username or email already exists."


def verify_user(username, password):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            return None
        if bcrypt.checkpw(password.encode(), row["password_hash"].encode()):
            return dict(row)
        return None


def get_user_by_id(user_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Conversations / Messages
# ---------------------------------------------------------------------------

def create_conversation(user_id, title="New Conversation"):
    conv_id = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, created_at) VALUES (?,?,?,?)",
            (conv_id, user_id, title, datetime.utcnow().isoformat())
        )
    return conv_id


def list_conversations(user_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM conversations WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def add_message(conversation_id, role, content, sources=None):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO messages (conversation_id, role, content, sources, created_at) VALUES (?,?,?,?,?)",
            (conversation_id, role, content, sources, datetime.utcnow().isoformat())
        )
        return cur.lastrowid


def get_messages(conversation_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC", (conversation_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_messages_for_user(user_id):
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT m.* FROM messages m
            JOIN conversations c ON m.conversation_id = c.id
            WHERE c.user_id = ?
            ORDER BY m.id ASC
        """, (user_id,)).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Feedback
# ---------------------------------------------------------------------------

def set_feedback(message_id, user_id, rating):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO feedback (message_id, user_id, rating, created_at)
            VALUES (?,?,?,?)
            ON CONFLICT(message_id, user_id) DO UPDATE SET rating=excluded.rating, created_at=excluded.created_at
        """, (message_id, user_id, rating, datetime.utcnow().isoformat()))


def get_feedback_for_message(message_id, user_id):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM feedback WHERE message_id = ? AND user_id = ?", (message_id, user_id)
        ).fetchone()
        return dict(row) if row else None


def feedback_stats():
    with get_conn() as conn:
        rows = conn.execute("SELECT rating, COUNT(*) as cnt FROM feedback GROUP BY rating").fetchall()
        return {r["rating"]: r["cnt"] for r in rows}


# ---------------------------------------------------------------------------
# Knowledge Base entries (manual)
# ---------------------------------------------------------------------------

def add_kb_entry(title, content, category, source_type, created_by):
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO kb_entries (title, content, category, source_type, created_by, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?)
        """, (title, content, category, source_type, created_by,
              datetime.utcnow().isoformat(), datetime.utcnow().isoformat()))
        return cur.lastrowid


def update_kb_entry(entry_id, title, content, category):
    with get_conn() as conn:
        conn.execute("""
            UPDATE kb_entries SET title=?, content=?, category=?, updated_at=? WHERE id=?
        """, (title, content, category, datetime.utcnow().isoformat(), entry_id))


def delete_kb_entry(entry_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM kb_entries WHERE id=?", (entry_id,))


def list_kb_entries():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM kb_entries ORDER BY updated_at DESC").fetchall()
        return [dict(r) for r in rows]


def get_kb_entry(entry_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM kb_entries WHERE id=?", (entry_id,)).fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# KB Documents (PDF / URL ingestion metadata)
# ---------------------------------------------------------------------------

def add_kb_document(filename, source_type, source_ref, chunk_count, uploaded_by):
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO kb_documents (filename, source_type, source_ref, chunk_count, uploaded_by, created_at)
            VALUES (?,?,?,?,?,?)
        """, (filename, source_type, source_ref, chunk_count, uploaded_by, datetime.utcnow().isoformat()))
        return cur.lastrowid


def list_kb_documents():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM kb_documents ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

def usage_stats():
    with get_conn() as conn:
        total_users = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        total_conversations = conn.execute("SELECT COUNT(*) c FROM conversations").fetchone()["c"]
        total_messages = conn.execute("SELECT COUNT(*) c FROM messages WHERE role='user'").fetchone()["c"]
        total_kb_entries = conn.execute("SELECT COUNT(*) c FROM kb_entries").fetchone()["c"]
        return {
            "total_users": total_users,
            "total_conversations": total_conversations,
            "total_user_messages": total_messages,
            "total_kb_entries": total_kb_entries,
        }
