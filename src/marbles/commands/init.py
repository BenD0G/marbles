"""`marbles init <name>` — register a new project in cwd."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from marbles import config, db, output

_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_MAX_NAME_LEN = 64

_COLLISION_MESSAGE = (
    'project "{name}" already exists.\n'
    "Project names are set once and cannot be reused. Pick a unique, descriptive\n"
    "name. For example:\n"
    "    marbles init {name}-worktree\n"
    "    marbles init {name}-experiments"
)


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "init",
        help="Initialize a new marbles project in this directory",
    )
    parser.add_argument(
        "name",
        help=(
            "Short project name. Immutable after init. "
            "Must match [a-z0-9][a-z0-9-]*."
        ),
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    name: str = args.name

    if not _NAME_PATTERN.match(name) or len(name) > _MAX_NAME_LEN:
        _fail(
            f"invalid project name {name!r}. Names must match "
            f"[a-z0-9][a-z0-9-]* and be at most {_MAX_NAME_LEN} chars."
        )
        return 1

    work = Path.cwd()
    existing_config = work / config.CONFIG_DIR / config.CONFIG_FILE
    if existing_config.exists():
        _fail(
            f"a marbles project already exists in this directory "
            f"({existing_config})."
        )
        return 1

    conn = db.connect()
    try:
        existing = conn.execute(
            "SELECT 1 FROM projects WHERE name = ?",
            (name,),
        ).fetchone()
        if existing is not None:
            _fail(_COLLISION_MESSAGE.format(name=name))
            return 1

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn.execute(
            "INSERT INTO projects (name, created_at) VALUES (?, ?)",
            (name, now),
        )
        conn.commit()
    finally:
        conn.close()

    config.write_config(work, name)
    _ensure_gitignored(work)

    print(output.confirm("Initialized marbles project:", name))
    return 0


def _ensure_gitignored(work: Path) -> None:
    """Add `.marbles/` to .gitignore if present; warn to stderr if not."""
    gitignore = work / ".gitignore"
    if not gitignore.exists():
        sys.stderr.write(
            f"Warning: no .gitignore found in {work}. Make sure to gitignore "
            ".marbles/ if this directory is in a git repo.\n"
        )
        return

    content = gitignore.read_text()
    lines = content.splitlines()
    if ".marbles/" in lines or ".marbles" in lines:
        return

    suffix = ""
    if content and not content.endswith("\n"):
        suffix = "\n"
    gitignore.write_text(content + suffix + ".marbles/\n")


def _fail(message: str) -> None:
    sys.stderr.write(output.render_error(message) + "\n")
