"""`marbles close <id> [<id> ...]` — close one or more marbles."""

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
        "close", help="Close one or more marbles (bulk supported)"
    )
    parser.add_argument("ids", nargs="+", help="Marble IDs to close")
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1

    targets: list[tuple[str, int]] = []
    for raw in args.ids:
        local_id = parse_marble_in_project(raw, project)
        if local_id is None:
            return 1
        targets.append((raw, local_id))

    conn = db.connect()
    try:
        for raw, local_id in targets:
            row = conn.execute(
                "SELECT status FROM marbles WHERE project = ? AND local_id = ?",
                (project, local_id),
            ).fetchone()
            if row is None:
                return fail(f"marble {raw} does not exist.")
            if row["status"] == "closed":
                return fail(f"marble {raw} is already closed.")

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with conn:
            for _, local_id in targets:
                conn.execute(
                    "UPDATE marbles SET status = 'closed', closed_at = ?, "
                    "updated_at = ? WHERE project = ? AND local_id = ?",
                    (now, now, project, local_id),
                )
    finally:
        conn.close()

    for raw, _ in targets:
        print(output.confirm("Closed", raw))
    return 0
