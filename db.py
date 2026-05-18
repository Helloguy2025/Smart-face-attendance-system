import sqlite3
from pathlib import Path
from typing import Optional

import numpy as np


DB_PATH = Path("attendance.db")


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            student_id TEXT UNIQUE,
            department TEXT,
            year TEXT,
            section_name TEXT,
            phone TEXT,
            email TEXT,
            encoding BLOB NOT NULL
        );

        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            status TEXT NOT NULL,
            details TEXT,
            timestamp TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_attendance_user_id ON attendance(user_id);
        CREATE INDEX IF NOT EXISTS idx_attendance_timestamp ON attendance(timestamp);
        CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs(timestamp);
        """
    )
    _ensure_user_columns(conn)
    conn.commit()


def _ensure_user_columns(conn: sqlite3.Connection) -> None:
    cols = conn.execute("PRAGMA table_info(users);").fetchall()
    col_names = {col[1] for col in cols}
    desired_columns = {
        "student_id": "TEXT",
        "department": "TEXT",
        "year": "TEXT",
        "section_name": "TEXT",
        "phone": "TEXT",
        "email": "TEXT",
    }
    for col_name, col_type in desired_columns.items():
        if col_name not in col_names:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_type};")

    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_student_id ON users(student_id);"
    )


def encoding_to_blob(encoding: np.ndarray) -> bytes:
    return encoding.astype(np.float32).tobytes()


def blob_to_encoding(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)
