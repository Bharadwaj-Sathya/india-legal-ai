"""Local copy of the laws, in SQLite, with a history of every change."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "laws.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS acts (
    uuid TEXT PRIMARY KEY,
    act_id TEXT NOT NULL,          -- links sections to their Act
    title TEXT NOT NULL,
    number TEXT, year TEXT, enacted TEXT, in_force_from TEXT, ministry TEXT,
    handle TEXT, modified TEXT NOT NULL, hash TEXT NOT NULL,
    removed_at TEXT
);
CREATE INDEX IF NOT EXISTS acts_by_act_id ON acts (act_id);

CREATE TABLE IF NOT EXISTS sections (
    uuid TEXT PRIMARY KEY,
    act_id TEXT NOT NULL,
    number TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL,
    footnote TEXT NOT NULL, position INTEGER, repealed INTEGER NOT NULL,
    handle TEXT, modified TEXT NOT NULL, hash TEXT NOT NULL,
    removed_at TEXT
);
CREATE INDEX IF NOT EXISTS sections_by_act ON sections (act_id);

-- What a section said before it changed or was removed.
CREATE TABLE IF NOT EXISTS section_history (
    uuid TEXT NOT NULL, number TEXT, title TEXT, text TEXT, footnote TEXT,
    replaced_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
    name TEXT PRIMARY KEY, md5 TEXT NOT NULL, handle TEXT, downloaded_at TEXT
);

CREATE TABLE IF NOT EXISTS runs (
    started_at TEXT PRIMARY KEY, finished_at TEXT, kind TEXT,
    added INTEGER, changed INTEGER, removed INTEGER
);
"""

COMPARED = {
    "acts": ("act_id", "title", "number", "year", "enacted", "in_force_from", "ministry"),
    "sections": ("act_id", "number", "title", "text", "footnote", "repealed"),
}


def connect(path: Path = DEFAULT_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def save(db: sqlite3.Connection, table: str, row: dict, now: str) -> str:
    """Insert or update one record. Returns "added", "changed" or "same"."""

    content = "\x1f".join(str(row[column]) for column in COMPARED[table])
    row = {**row, "hash": hashlib.sha256(content.encode()).hexdigest(), "removed_at": None}
    old = db.execute(f"SELECT * FROM {table} WHERE uuid = ?", [row["uuid"]]).fetchone()

    # India Code often touches records without changing them, so compare the
    # content, not the date.
    if old and old["hash"] == row["hash"] and not old["removed_at"]:
        db.execute(f"UPDATE {table} SET modified = ? WHERE uuid = ?", [row["modified"], row["uuid"]])
        return "same"

    if old and table == "sections":
        _keep_history(db, old, now)

    columns = ", ".join(row)
    marks = ", ".join("?" * len(row))
    db.execute(f"INSERT OR REPLACE INTO {table} ({columns}) VALUES ({marks})", list(row.values()))

    return "changed" if old else "added"


def mark_removed(db: sqlite3.Connection, table: str, present: set[str], now: str) -> int:
    """Flag records that are no longer published. Nothing is deleted."""

    gone = [
        row
        for row in db.execute(f"SELECT * FROM {table} WHERE removed_at IS NULL").fetchall()
        if row["uuid"] not in present
    ]

    for row in gone:
        if table == "sections":
            _keep_history(db, row, now)
        db.execute(f"UPDATE {table} SET removed_at = ? WHERE uuid = ?", [now, row["uuid"]])

    return len(gone)


def _keep_history(db: sqlite3.Connection, row: sqlite3.Row, now: str) -> None:
    db.execute(
        "INSERT INTO section_history VALUES (?, ?, ?, ?, ?, ?)",
        [row["uuid"], row["number"], row["title"], row["text"], row["footnote"], now],
    )
