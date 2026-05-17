"""`marbles claim <id>` — atomic open -> in_progress."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from marbles import db, output
from marbles.commands._resolve import (
    fail,
    parse_marble_in_project,
    resolve_project,
)


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "claim",
        help="Claim a marble (atomic open -> in_progress)",
    )
    parser.add_argument("id", help="Marble ID")
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    local_id = parse_marble_in_project(args.id, project)
    if local_id is None:
        return 1

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn = db.connect()
    try:
        cursor = conn.execute(
            "UPDATE marbles SET status = 'in_progress', updated_at = ? "
            "WHERE project = ? AND local_id = ? AND status = 'open'",
            (now, project, local_id),
        )
        conn.commit()

        if cursor.rowcount == 1:
            print(output.confirm("Claimed", args.id))
            return 0

        row = conn.execute(
            "SELECT status FROM marbles WHERE project = ? AND local_id = ?",
            (project, local_id),
        ).fetchone()
        if row is None:
            return fail(f"marble {args.id} does not exist.")
        return fail(
            f"marble {args.id} cannot be claimed (status: {row['status']})."
        )
    finally:
        conn.close()
