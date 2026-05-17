"""`marbles show <id>` — print a marble's full state."""

from __future__ import annotations

import argparse
import json
import sys

from marbles import config, db, output
from marbles.ids import (
    format_escalation_id,
    format_improvement_id,
    format_marble_id,
    parse_marble_id,
)


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("show", help="Show a marble's full state")
    parser.add_argument("id", help="Marble ID, e.g. marbles-3")
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    try:
        project = config.current_project()
    except config.NotAMarblesProjectError as exc:
        return _fail(str(exc))

    try:
        m_project, local_id = parse_marble_id(args.id)
    except ValueError as exc:
        return _fail(str(exc))

    if m_project != project:
        return _fail(
            f"marble {args.id} does not belong to this project ({project!r})."
        )

    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT rowid, title, description, filepaths, status, "
            "created_at, updated_at, closed_at "
            "FROM marbles WHERE project = ? AND local_id = ?",
            (project, local_id),
        ).fetchone()
        if row is None:
            return _fail(f"marble {args.id} does not exist.")

        marble = {
            "id": format_marble_id(project, local_id),
            "title": row["title"],
            "description": row["description"],
            "filepaths": json.loads(row["filepaths"]),
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "closed_at": row["closed_at"],
        }

        blocked_by = [
            format_marble_id(project, r["blocks_local_id"])
            for r in conn.execute(
                "SELECT blocks_local_id FROM deps "
                "WHERE project = ? AND marble_local_id = ? "
                "ORDER BY blocks_local_id",
                (project, local_id),
            )
        ]

        blocks = [
            format_marble_id(project, r["marble_local_id"])
            for r in conn.execute(
                "SELECT marble_local_id FROM deps "
                "WHERE project = ? AND blocks_local_id = ? "
                "ORDER BY marble_local_id",
                (project, local_id),
            )
        ]

        improvements = [
            {
                "id": format_improvement_id(r["rowid"]),
                "description": r["description"],
            }
            for r in conn.execute(
                "SELECT rowid, description FROM improvements "
                "WHERE marble_id = ? AND status = 'open' "
                "ORDER BY rowid",
                (row["rowid"],),
            )
        ]

        escalations = [
            {
                "id": format_escalation_id(r["rowid"]),
                "description": r["description"],
            }
            for r in conn.execute(
                "SELECT rowid, description FROM escalations "
                "WHERE marble_id = ? AND status = 'open' "
                "ORDER BY rowid",
                (row["rowid"],),
            )
        ]
    finally:
        conn.close()

    print(
        output.render_marble(
            marble,
            blocked_by=blocked_by,
            blocks=blocks,
            improvements=improvements,
            escalations=escalations,
        )
    )
    return 0


def _fail(message: str) -> int:
    sys.stderr.write(output.render_error(message) + "\n")
    return 1
