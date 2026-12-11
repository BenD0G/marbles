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

SCHEMA_VERSION = 4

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
    # Streams: the plain-English layer over marbles. A stream is a big goal,
    # its stations are the stages to it, its steps are the few things to do
    # at each station. A marble belongs to at most one step (step_id); a step's
    # state is worked out from its marbles. needs_you holds the one-line plain
    # version of what the human must do, on an ordinary marble. Improvements
    # and escalations are retired: their tables stay as history, and an
    # escalation that was moved to a needs-you marble records it in moved_to.
    4: """
    CREATE TABLE streams (
        rowid       INTEGER PRIMARY KEY AUTOINCREMENT,
        project     TEXT NOT NULL,
        key         TEXT NOT NULL,
        name        TEXT NOT NULL,
        goal        TEXT NOT NULL DEFAULT '',
        now         TEXT NOT NULL DEFAULT '',
        now_at      TEXT,
        colour      TEXT NOT NULL DEFAULT '',
        status      TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'done', 'dropped')),
        position    INTEGER NOT NULL DEFAULT 0,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL,
        UNIQUE (project, key)
    );

    CREATE TABLE stations (
        rowid       INTEGER PRIMARY KEY AUTOINCREMENT,
        stream_id   INTEGER NOT NULL REFERENCES streams (rowid),
        name        TEXT NOT NULL,
        position    INTEGER NOT NULL,
        created_at  TEXT NOT NULL
    );

    CREATE TABLE steps (
        rowid       INTEGER PRIMARY KEY AUTOINCREMENT,
        station_id  INTEGER NOT NULL REFERENCES stations (rowid),
        text        TEXT NOT NULL,
        note        TEXT NOT NULL DEFAULT '',
        state       TEXT NOT NULL DEFAULT 'auto'
                    CHECK (state IN ('auto', 'done', 'dropped')),
        position    INTEGER NOT NULL,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL,
        done_at     TEXT
    );

    CREATE TABLE ideas (
        rowid       INTEGER PRIMARY KEY AUTOINCREMENT,
        project     TEXT NOT NULL,
        stream_id   INTEGER REFERENCES streams (rowid),
        text        TEXT NOT NULL,
        origin      TEXT NOT NULL DEFAULT '',
        fate        TEXT NOT NULL DEFAULT 'new'
                    CHECK (fate IN ('new', 'taken', 'parked', 'dropped')),
        why         TEXT NOT NULL DEFAULT '',
        step_id     INTEGER REFERENCES steps (rowid),
        source      TEXT NOT NULL DEFAULT '',
        created_at  TEXT NOT NULL,
        decided_at  TEXT
    );

    CREATE INDEX idx_ideas_project ON ideas (project, fate);

    CREATE TABLE plain_words (
        project     TEXT NOT NULL,
        word        TEXT NOT NULL,
        PRIMARY KEY (project, word)
    );

    ALTER TABLE marbles ADD COLUMN step_id INTEGER REFERENCES steps (rowid);
    ALTER TABLE marbles ADD COLUMN needs_you TEXT;
    ALTER TABLE escalations ADD COLUMN moved_to TEXT;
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
