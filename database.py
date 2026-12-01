import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "misinfo.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS shares (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_user INTEGER NOT NULL,
            target_user INTEGER NOT NULL,
            content_id INTEGER,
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
    rows = conn.execute("SELECT id, name FROM users").fetchall()
    conn.close()
    return rows


def get_shares():
    conn = get_conn()
    rows = conn.execute("SELECT source_user, target_user FROM shares").fetchall()
    conn.close()
    return rows