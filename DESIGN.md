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
- A plain-English view for the human: **streams** (big goals, their stations
  and steps) whose progress is worked out from the marbles, published as one
  page (section 7)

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
  `marbles init <name>`. Examples: `marbles`, `app-engine`, `ai-features`.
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
    status      TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open', 'in_progress', 'closed')),
    created_at  TEXT NOT NULL,           -- ISO-8601 UTC
    updated_at  TEXT NOT NULL,
    closed_at   TEXT,
    UNIQUE (project, local_id)
);
CREATE INDEX idx_marbles_project_status ON marbles (project, status);
```

**External ID:** `<project>-<local_id>`, e.g. `marbles-1`, `app-engine-42`.
This is what agents read, write, and pass to the CLI.

**Project registration:** every project is recorded in a `projects` table
(`name PRIMARY KEY`, `created_at`) at `marbles init` time, so name uniqueness
holds even for projects with zero marbles yet.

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

## 7. Streams, needs-you and ideas

The human does not read marbles. They follow a few big **streams** on one
page. A stream (`streams`: key, plain name, goal, "where we are" with its
time, colour, status, order) has **stations** (its stages, in order), each
with a few **steps** (plain text, optional note, order, and a state that is
`auto` unless set `done` or `dropped` by hand for a step with no marbles).

- `marbles.step_id` puts a marble under a step (at most one).
- A step's marbles are its own plus, walking blockers, the open marbles they
  wait on that no other step claims (closed blockers count, the walk stops
  there). A blocker under another step makes this step *wait* on that one.
- A step's state is worked out on every read, first match wins: done or
  dropped by hand; *you* (an open, unblocked marble needs the human); done
  (all its marbles closed); doing (one is in progress); waits (on another
  step); next.
- `marbles.needs_you` is the one-line plain version of what the human must
  do. It counts as "needs you" only once nothing blocks the marble; before
  that it is the human's *later*.
- `ideas` (plain text, who raised it, stream or unsorted, fate
  new/taken/parked/dropped, a plain reason) keep every idea until decided.
- `plain_words` is the project's allowlist for the plain-English check.

Every plain field goes through `marbles.plain.check` on write: word limits
(5 for names, 10 for a step, 15 for notes and ideas, 20 for a needs-you
line, 25 for a goal, sentences under 20), and no task ids, PR numbers, file
paths, code symbols, camel or Pascal case, hashes, letter-and-digit codes or
acronyms outside the allowlist.

"Where we are" is five labelled lines, stored as `Label: text` lines
(`plain.NOW_LINES`: Now, Result, Blocking, Next, Needs you), each at most 16
words and 60 in all, always all five. Readers tested on free paragraphs
missed whether they were needed and what came next; fixed labels put each
answer in the same place. The board shows them as a labelled list (older free
text as a paragraph).

`marbles board` renders the page (`board.html`, data inline as JSON). A
project opts into publishing with `"board": {"publish": "<command>"}` in its
`.marbles/config`; after any changing command, marbles starts one detached,
delayed `board --auto`, which runs the command with the page's path only if
the data changed since the last publish.

**Retired: improvements and escalations.** Nobody read them back, and the
choice between three kinds of record made filing harder. Their tables stay
as history (`show imp-N` / `esc-N`); `escalations.moved_to` names the marble
an open escalation became. The old commands print what to do instead.

---

## 8. CLI surface

### Project lifecycle
- `marbles init <name>` — create project, write `.marbles/config`, ensure gitignore
- `marbles status` — show current project name + DB path + marble counts

### Marbles
- `marbles create <title> [--description ...] [--blocked-by <id> ...]` — new marble; deps can be set inline
- `marbles list [--status open|in_progress|closed|all]` — defaults to open+in_progress; open needs-you marbles are listed first
- `marbles ready` — open marbles whose `blocked_by` set is fully closed
- `marbles show <id>` — full marble view: fields, deps, its stream step and needs-you line
- `marbles claim <id>` — atomic `open → in_progress` (errors if already claimed)
- `marbles update <id> [--title ...] [--description ...]`
- `marbles close <id> [<id> ...]` — bulk close supported; no reason field
- `marbles reopen <id>` — `closed → open`
- `marbles search <query>` — substring search over title + description

### Dependencies
- `marbles dep add <marble> <blocked-by>` — add edge
- `marbles dep rm <marble> <blocked-by>` — remove edge

### Streams
- `marbles stream add <key> --name ... --goal ...` / `list` / `show <key>` / `now <key> "<text>"` / `update <key> ...`
- `marbles station add <stream> "<name>" [--before stn-N]` / `update stn-N` / `rm stn-N`
- `marbles step add stn-N "<text>" [--note ...] [--marble <id> ...]` / `update step-N [--text|--note|--state|--station|--before]` / `rm step-N`
- `marbles create|update <id> --step step-N` (or `--step none`), `--needs-you "<plain line>"` (`""` clears)
- `marbles needs` — open needs-you marbles, now or later
- `marbles idea add "<text>" [--stream <key>] [--from <who>]` / `take|park|drop <id> --why ...` / `move` / `reopen`; `marbles ideas`
- `marbles words [add|rm <word> ...]` — the plain-English allowlist
- `marbles board [--out <file>] [--json] [--publish]`

### Output format

One mode for everything — a compact, label-rich text format designed for LLM
agents reading bash transcripts. No `--json` flag (except `board --json`, the
board's data). No alternate formats.

- **Single record** (`show`, `create`, `claim`): `key: value` lines with the
  marble's external ID and status on the first line.
  ```
  marbles-1 [open] Build the CLI

  Description:
    A Python CLI for marble issue tracking.

  Blocked by: (none)
  Created: 2026-05-17T10:30:00Z
  Updated: 2026-05-17T10:30:00Z
  ```
- **Multi record** (`list`, `ready`, `search`, `needs`, `ideas`, `stream list`):
  aligned columnar output.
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
- **Station, step and idea IDs:** `stn-<n>`, `step-<n>`, `idea-<n>` (global
  rowids, checked against the current project).
- **Retired:** `imp-<n>` and `esc-<n>` (history only).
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
