"""Database access for marbles.

One SQLite database shared across all marbles projects on this machine.
Location resolves as $MARBLES_DB, then $XDG_DATA_HOME/marbles/marbles.db,
then ~/.local/share/marbles/marbles.db.

Connections enable WAL (multiple agents can read/write concurrently) and
foreign keys, and run any pending schema migrations to head.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

SCHEMA_VERSION = 3

MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE projects (
        name       TEXT PRIMARY KEY,
        created_at TEXT NOT NULL
    );

    CREATE TABLE marbles (
        rowid       INTEGER PRIMARY KEY AUTOINCREMENT,
        project     TEXT NOT NULL,
        local_id    INTEGER NOT NULL,
        title       TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        filepaths   TEXT NOT NULL DEFAULT '[]',
        status      TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'in_progress', 'closed')),
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL,
        closed_at   TEXT,
        UNIQUE (project, local_id)
    );

    CREATE INDEX idx_marbles_project_status ON marbles (project, status);

    CREATE TABLE deps (
        project          TEXT NOT NULL,
        marble_local_id  INTEGER NOT NULL,
        blocks_local_id  INTEGER NOT NULL,
        PRIMARY KEY (project, marble_local_id, blocks_local_id),
        FOREIGN KEY (project, marble_local_id)
            REFERENCES marbles (project, local_id),
        FOREIGN KEY (project, blocks_local_id)
            REFERENCES marbles (project, local_id)
    );

    CREATE INDEX idx_deps_blocks ON deps (project, blocks_local_id);

    CREATE TABLE improvements (
        rowid       INTEGER PRIMARY KEY AUTOINCREMENT,
        project     TEXT NOT NULL,
        marble_id   INTEGER,
        description TEXT NOT NULL,
        status      TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'closed')),
        created_at  TEXT NOT NULL,
        closed_at   TEXT,
        FOREIGN KEY (marble_id) REFERENCES marbles (rowid)
    );

    CREATE INDEX idx_improvements_project_status
        ON improvements (project, status);

    CREATE TABLE escalations (
        rowid       INTEGER PRIMARY KEY AUTOINCREMENT,
        project     TEXT NOT NULL,
        marble_id   INTEGER,
        description TEXT NOT NULL,
        status      TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'closed')),
        created_at  TEXT NOT NULL,
        closed_at   TEXT,
        FOREIGN KEY (marble_id) REFERENCES marbles (rowid)
    );

    CREATE INDEX idx_escalations_project_status
        ON escalations (project, status);
    """,
    2: """
    ALTER TABLE projects ADD COLUMN next_marble_id INTEGER NOT NULL DEFAULT 1;
    UPDATE projects SET next_marble_id = COALESCE(
        (SELECT MAX(local_id) + 1 FROM marbles WHERE marbles.project = projects.name),
        1
    );
    """,
    3: """
    ALTER TABLE marbles DROP COLUMN filepaths;
    """,
}


def get_db_path() -> Path:
    """Resolve the DB file path. No side effects."""
    explicit = os.environ.get("MARBLES_DB")
    if explicit:
        return Path(explicit)
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "marbles" / "marbles.db"


def connect() -> sqlite3.Connection:
    """Open a connection, enable WAL + FKs, and run migrations to head."""
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for version in sorted(MIGRATIONS):
        if version <= current:
            continue
        conn.executescript(MIGRATIONS[version])
        conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()
