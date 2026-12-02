import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "misinfo.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    followers INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY,
    headline TEXT NOT NULL,
    label INTEGER NOT NULL,
    author_id INTEGER NOT NULL,
    created_at TEXT,
    FOREIGN KEY (author_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS shares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_user INTEGER NOT NULL,
    target_user INTEGER NOT NULL,
    content_id INTEGER NOT NULL,
    hop INTEGER DEFAULT 1,
    shared_at TEXT,
    FOREIGN KEY (source_user) REFERENCES users(id),
    FOREIGN KEY (target_user) REFERENCES users(id),
    FOREIGN KEY (content_id) REFERENCES posts(id)
);
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT,
    label TEXT,
    confidence REAL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    if cols and "followers" not in cols:
        conn.executescript("DROP TABLE IF EXISTS shares; DROP TABLE IF EXISTS users;")
    conn.executescript(SCHEMA)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS contents (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            label TEXT NOT NULL,          -- 'fake' or 'real'
            origin_user INTEGER,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS shares (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_user INTEGER NOT NULL,
            target_user INTEGER NOT NULL,
            content_id INTEGER,
            shared_at TEXT,
            depth INTEGER DEFAULT 1,
            FOREIGN KEY (source_user) REFERENCES users(id),
            FOREIGN KEY (target_user) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT,
            label TEXT,
            confidence REAL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    conn.commit()
    conn.close()


def count(table):
    conn = get_conn()
    n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    conn.close()
    return n


def save_prediction(text, label, confidence):
    conn = get_conn()
    conn.execute(
        "INSERT INTO predictions (text, label, confidence) VALUES (?, ?, ?)",
        (text, label, confidence),
    )
    conn.commit()
    conn.close()


def get_users():
    conn = get_conn()
    rows = conn.execute("SELECT id, name, followers FROM users").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_posts():
    conn = get_conn()
    rows = conn.execute("SELECT id, headline, label, author_id, created_at FROM posts").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_shares():
    conn = get_conn()
    rows = conn.execute(
        "SELECT source_user, target_user, content_id, hop, shared_at FROM shares"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_contents():
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, title, label, origin_user, created_at FROM contents"
    ).fetchall()
    conn.close()
    return rows

def get_shares_detailed():
    conn = get_conn()
    rows = conn.execute("""
        SELECT source_user, target_user, content_id, shared_at,
               COALESCE(depth, hop, 1) AS depth
        FROM shares
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]