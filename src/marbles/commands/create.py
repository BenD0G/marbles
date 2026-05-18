"""`marbles create <title>` — create a new marble (optionally with deps)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from marbles import config, db, output
from marbles.ids import format_marble_id, parse_marble_id


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("create", help="Create a new marble")
    parser.add_argument("title", help="One-line summary")
    parser.add_argument(
        "--description",
        default="",
        help="Longer body. Bury filepaths and context here unless they need to be queryable.",
    )
    parser.add_argument(
        "--filepath",
        action="append",
        default=[],
        metavar="PATH",
        help="A relevant filepath (repeat for multiple).",
    )
    parser.add_argument(
        "--blocked-by",
        action="append",
        default=[],
        dest="blocked_by",
        metavar="<id>",
        help="Marble ID this depends on (repeat for multiple).",
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    try:
        project = config.current_project()
    except config.NotAMarblesProjectError as exc:
        return _fail(str(exc))

    title = args.title.strip()
    if not title:
        return _fail("title must not be empty")

    blocked_by_locals: list[int] = []
    for raw in args.blocked_by:
        try:
            bp_project, bp_local = parse_marble_id(raw)
        except ValueError as exc:
            return _fail(str(exc))
        if bp_project != project:
            return _fail(
                f"--blocked-by {raw} refers to a different project "
                f"({bp_project!r}); the current project is {project!r}."
            )
        blocked_by_locals.append(bp_local)

    conn = db.connect()
    try:
        for bp_local in blocked_by_locals:
            row = conn.execute(
                "SELECT 1 FROM marbles WHERE project = ? AND local_id = ?",
                (project, bp_local),
            ).fetchone()
            if row is None:
                return _fail(
                    f"--blocked-by {format_marble_id(project, bp_local)} does not exist."
                )

        with conn:
            cursor = conn.execute(
                "UPDATE projects SET next_marble_id = next_marble_id + 1 "
                "WHERE name = ?",
                (project,),
            )
            if cursor.rowcount != 1:
                return _fail(
                    f"project {project!r} is not registered in the marbles "
                    "DB. Run `marbles init` first."
                )
            row = conn.execute(
                "SELECT next_marble_id - 1 AS issued "
                "FROM projects WHERE name = ?",
                (project,),
            ).fetchone()
            local_id = row["issued"]

            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            conn.execute(
                "INSERT INTO marbles "
                "(project, local_id, title, description, filepaths, status, "
                "created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, 'open', ?, ?)",
                (
                    project,
                    local_id,
                    title,
                    args.description or "",
                    json.dumps(args.filepath or []),
                    now,
                    now,
                ),
            )
            for bp_local in blocked_by_locals:
                conn.execute(
                    "INSERT INTO deps (project, marble_local_id, blocks_local_id) "
                    "VALUES (?, ?, ?)",
                    (project, local_id, bp_local),
                )
    finally:
        conn.close()

    new_id = format_marble_id(project, local_id)
    print(output.confirm("Created", new_id, title))
    return 0


def _fail(message: str) -> int:
    sys.stderr.write(output.render_error(message) + "\n")
    return 1
