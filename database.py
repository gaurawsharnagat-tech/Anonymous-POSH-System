import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
# On Render, mount a persistent disk (for example /var/data) and set DATABASE_PATH=/var/data/database.db.
DATABASE = Path(os.environ.get("DATABASE_PATH", str(BASE_DIR / "database.db")))
DATABASE.parent.mkdir(parents=True, exist_ok=True)


def get_connection():
    connection = sqlite3.connect(DATABASE, timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 20000")
    return connection


def initialize_database():
    connection = get_connection()
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS complaints (
                complaint_id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                incident_date TEXT NOT NULL,
                department TEXT,
                description TEXT NOT NULL,
                additional_details TEXT,
                status TEXT NOT NULL DEFAULT 'Submitted',
                created_at TEXT NOT NULL
            )
        """)
        connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
    print(f"Database initialized at: {DATABASE}")
