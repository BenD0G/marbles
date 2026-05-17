# Marbles — Design Spec

A replacement for `beads`, optimized for use by AI agents in a single-developer
workflow. CLI-first. Single local SQLite DB. Python 3, stdlib only.

---

## 1. Goals & non-goals

**Goals**
- Snappy, unambiguous CLI that agents reach for reflexively
- Single local store, queryable, durable, trivial to install
- Rock-solid per-project isolation: an agent working in project A cannot see or
  mutate project B's marbles without explicit cross-project intent
- First-class surfaces for the two things bd's `memory` failed to capture:
  **process improvements** (friction agents noticed while working) and
  **human escalations** (things that need the human's attention)

**Non-goals**
- No remote sync (no Dolt, no push/pull, no multi-machine merge)
- No issue typing (`task` / `epic` / `bug` / `feature` — gone)
- No `bd remember` / `memory` concept
- No `--discovered-from` (or any dep type beyond `blocked_by`)
- No assignee, maintainer, contributor, or any other identity field
- No priority field
- No append-only `notes` field on marbles (updates overwrite `description`)

---

## 2. Install & runtime

- **Language:** Python 3 (stdlib only — `sqlite3`, `argparse`, `json`, `pathlib`,
  `os`, `sys`, `datetime`). No `pip install`. No third-party dependencies.
- **Distribution:** single-file script + console-script entry; installable via
  `pipx install marbles` from a local checkout, or just dropped on `$PATH`.
- **Binary name:** `marbles` (no short alias).

---

## 3. Storage

- One SQLite database, location resolved as:
  1. `$MARBLES_DB` if set (full path to a `.db` file — for tests/scratch)
  2. else `$XDG_DATA_HOME/marbles/marbles.db`
  3. else `~/.local/share/marbles/marbles.db`
- Created on first use; directory created if missing.
- SQLite in **WAL mode** for concurrent agent safety.
- All projects share this one DB; isolation is enforced at the query layer
  (every read/write filters by `project`).

---

## 4. Project model

- A project is identified by a **short human-chosen name**, set once at
  `marbles init <name>`. Examples: `marbles`, `seventh-chronicle`, `ai-features`.
- Names are **immutable** and **globally unique** within the DB.
- `marbles init <name>` writes `.marbles/config` (JSON: `{"project": "<name>",
  "version": 1}`) to the current directory.
- `init` does **not** require a git repo.
- `.marbles/config` is **always gitignored** — `init` will add `.marbles/` to
  `.gitignore` if a `.gitignore` is present, and warn if not.
- **Collision behavior:** if `<name>` already exists, `init` errors out with a
  message that explicitly tells the agent the name is taken and suggests
  appending a descriptive suffix:
  ```
  Error: project "marbles" already exists.
  Project names are set once and cannot be reused. Pick a unique, descriptive
  name. For example:
      marbles init marbles-worktree
      marbles init marbles-experiments
  ```
- After init, **no command needs the project name as an argument.** Every CLI
  invocation walks up the directory tree from `cwd` looking for `.marbles/config`,
  reads the project name, and scopes all queries to it. The agent never has to
  remember the name.
- Worktrees and clones of the same git repo are treated as **separate
  projects**. Each gets its own `marbles init <descriptive-name>`. Marbles do
  not cross worktree boundaries.

---

## 5. Marble schema

```sql
CREATE TABLE marbles (
    rowid       INTEGER PRIMARY KEY AUTOINCREMENT,
    project     TEXT NOT NULL,
    local_id    INTEGER NOT NULL,        -- per-project sequential, starts at 1
    title       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    filepaths   TEXT NOT NULL DEFAULT '[]', -- JSON array of strings
    status      TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open', 'in_progress', 'closed')),
    created_at  TEXT NOT NULL,           -- ISO-8601 UTC
    updated_at  TEXT NOT NULL,
    closed_at   TEXT,
    UNIQUE (project, local_id)
);
CREATE INDEX idx_marbles_project_status ON marbles (project, status);
```

**External ID:** `<project>-<local_id>`, e.g. `marbles-1`, `seventh-chronicle-42`.
This is what agents read, write, and pass to the CLI.

**Project registration:** every project is recorded in a `projects` table
(`name PRIMARY KEY`, `created_at`) at `marbles init` time, so name uniqueness
holds even for projects with zero marbles yet.

**`filepaths`:** JSON array of plain strings. No validation against the
filesystem, no line ranges. Examples: `["src/auth.py", "tests/test_auth.py"]`.
Enables `marbles grep <substring>` to find every marble touching a file.

**`description`:** free text. Holds what bd would have split between
description, context, and notes. Set at create; subsequent `update --description`
overwrites.

**Status state machine:**
```
open ──claim──▶ in_progress ──close──▶ closed
  │                  │
  └──────close───────┘
```
`reopen` moves `closed → open`.

---

## 6. Dependencies

```sql
CREATE TABLE deps (
    project          TEXT NOT NULL,
    marble_local_id  INTEGER NOT NULL,   -- the marble that is blocked
    blocks_local_id  INTEGER NOT NULL,   -- the marble blocking it
    PRIMARY KEY (project, marble_local_id, blocks_local_id),
    FOREIGN KEY (project, marble_local_id) REFERENCES marbles (project, local_id),
    FOREIGN KEY (project, blocks_local_id) REFERENCES marbles (project, local_id)
);
```

- One edge type only: `blocked_by` (A depends on B → A cannot be `ready` until
  B is closed).
- Deps are strictly within-project. The schema enforces this via the composite
  FK referencing `(project, local_id)`.
- Cycles are rejected at insertion time (CLI runs a quick DFS).

---

## 7. Improvements & escalations

Two tables, identical shape. Improvements are friction notes (low-stakes
"this was annoying"). Escalations are things that need the human's eyes.

```sql
CREATE TABLE improvements (
    rowid        INTEGER PRIMARY KEY AUTOINCREMENT,
    project      TEXT NOT NULL,
    marble_id    INTEGER,             -- nullable; FK to marbles.rowid
    description  TEXT NOT NULL,       -- the body
    status       TEXT NOT NULL DEFAULT 'open'
                 CHECK (status IN ('open', 'closed')),
    created_at   TEXT NOT NULL,
    closed_at    TEXT,
    FOREIGN KEY (marble_id) REFERENCES marbles (rowid)
);
CREATE INDEX idx_improvements_project_status ON improvements (project, status);

CREATE TABLE escalations (
    -- same columns as improvements
);
CREATE INDEX idx_escalations_project_status ON escalations (project, status);
```

- `marble_id` is **optional**: improvements/escalations can stand alone.
- Open/closed lifecycle. Closing is a single state flip — no `closed_reason`.
- **Both tables are project-scoped** by the `project` column — same isolation
  guarantee as marbles.
- Cross-project review uses dedicated commands: `marbles improvements --all-projects`
  and `marbles escalations --all-projects`.

---

## 8. CLI surface

### Project lifecycle
- `marbles init <name>` — create project, write `.marbles/config`, ensure gitignore
- `marbles status` — show current project name + DB path + marble counts

### Marbles
- `marbles create <title> [--description ...] [--filepath PATH ...] [--blocked-by <id> ...]` — new marble; deps can be set inline
- `marbles list [--status open|in_progress|closed|all]` — defaults to open+in_progress; if there are open escalations, lists them first
- `marbles ready` — open marbles whose `blocked_by` set is fully closed
- `marbles show <id>` — full marble view: fields, deps, linked improvements/escalations
- `marbles claim <id>` — atomic `open → in_progress` (errors if already claimed)
- `marbles update <id> [--title ...] [--description ...] [--filepath ...]`
- `marbles close <id> [<id> ...]` — bulk close supported; no reason field
- `marbles reopen <id>` — `closed → open`
- `marbles search <query>` — substring search over title + description
- `marbles filepaths-grep <substring>` — find marbles whose filepaths contain the substring

### Dependencies
- `marbles dep add <marble> <blocked-by>` — add edge
- `marbles dep rm <marble> <blocked-by>` — remove edge

### Improvements
- `marbles improve "<text>" [--marble <id>]` — record an improvement
- `marbles improvements [--all-projects]` — list open
- `marbles improvement close <improvement-id>`

### Escalations
- `marbles raise "<text>" [--marble <id>]` — escalate to human
- `marbles escalations [--all-projects]` — list open
- `marbles escalation close <escalation-id>`

### Output format

One mode for everything — a compact, label-rich text format designed for LLM
agents reading bash transcripts. No `--json` flag. No alternate formats.

- **Single record** (`show`, `create`, `claim`): `key: value` lines with the
  marble's external ID and status on the first line.
  ```
  marbles-1 [open] Build the CLI

  Description:
    A Python CLI for marble issue tracking.

  Filepaths:
    src/cli.py
    src/db.py

  Blocked by: (none)
  Created: 2026-05-17T10:30:00Z
  Updated: 2026-05-17T10:30:00Z
  ```
- **Multi record** (`list`, `ready`, `search`, `filepaths-grep`,
  `improvements`, `escalations`): aligned columnar output.
  ```
  ID            STATUS        TITLE
  marbles-1     open          Build the CLI
  marbles-2     in_progress   Wire up the dep graph
  ```
- **Confirmations** (`close`, `update`, `dep add`, etc.): one terse line.
  `Closed marbles-3`. `Updated marbles-2`. `Added blocked-by: marbles-2 → marbles-1`.
- **Empty results**: `(none)` rather than blank output.
- **Errors**: written to stderr, exit code non-zero, one human-readable line.
  `Error: project "marbles" already exists. ...`

---

## 9. ID conventions

- **Marble IDs:** `<project>-<n>`, e.g. `marbles-1`. Local counter per project.
- **Improvement IDs:** `imp-<global-rowid>`, e.g. `imp-17`. Global counter
  because improvements may be reviewed across projects.
- **Escalation IDs:** `esc-<global-rowid>`, e.g. `esc-3`.
- Internally the DB uses surrogate `rowid` keys; the prefixed form is what the
  CLI shows and accepts.

---

## 10. Concurrency

- SQLite in WAL mode: many readers, one writer. Adequate for any plausible
  agent workload on one machine.
- `marbles claim <id>` is a single transaction: `UPDATE marbles SET status =
  'in_progress' WHERE project = ? AND local_id = ? AND status = 'open'`. If
  zero rows are affected, the claim failed (already claimed or doesn't exist).
- No file locks beyond what SQLite provides.

---

## 11. Migration & schema versioning

- `PRAGMA user_version` tracks schema version.
- Migrations are idempotent SQL scripts run at CLI startup if `user_version`
  is behind. Initial schema = `user_version = 1`.
- No migration from `bd` data in v1. (If we want it later, a `marbles
  import-bd <path>` subcommand can read the bd SQLite/Dolt store.)

---

## 12. Open questions / known trade-offs

- **No way to rename a project.** Documented as an explicit invariant. If
  someone really needs to rename, they can `sqlite3` the DB directly. We
  could add `marbles project rename` later if it becomes a real pain point.
- **Worktrees become separate projects.** Marbles can't reference each other
  across worktrees. Accepted trade-off: keeps the isolation guarantee
  absolute.
- **No backup story in v1.** The DB is one file at a known path; the user
  can `cp` it. We may add `marbles export` later.
