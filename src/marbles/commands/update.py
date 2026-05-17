"""`marbles update <id>` — change a marble's title/description/filepaths."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from marbles import db, output
from marbles.commands._resolve import (
    fail,
    parse_marble_in_project,
    resolve_project,
)


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "update",
        help="Update a marble's title, description, or filepaths",
    )
    parser.add_argument("id", help="Marble ID, e.g. marbles-3")
    parser.add_argument("--title")
    parser.add_argument("--description")
    parser.add_argument(
        "--filepath",
        action="append",
        default=None,
        metavar="PATH",
        help="REPLACES the filepaths list (repeat for multiple).",
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    local_id = parse_marble_in_project(args.id, project)
    if local_id is None:
        return 1

    if args.title is None and args.description is None and args.filepath is None:
        return fail(
            "nothing to update (pass --title, --description, or --filepath)"
        )

    sets: list[str] = []
    params: list = []
    if args.title is not None:
        if not args.title.strip():
            return fail("--title must not be empty")
        sets.append("title = ?")
        params.append(args.title.strip())
    if args.description is not None:
        sets.append("description = ?")
        params.append(args.description)
    if args.filepath is not None:
        sets.append("filepaths = ?")
        params.append(json.dumps(args.filepath))

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sets.append("updated_at = ?")
    params.append(now)

    conn = db.connect()
    try:
        existing = conn.execute(
            "SELECT 1 FROM marbles WHERE project = ? AND local_id = ?",
            (project, local_id),
        ).fetchone()
        if existing is None:
            return fail(f"marble {args.id} does not exist.")

        params.extend([project, local_id])
        conn.execute(
            f"UPDATE marbles SET {', '.join(sets)} "
            "WHERE project = ? AND local_id = ?",
            params,
        )
        conn.commit()
    finally:
        conn.close()

    print(output.confirm("Updated", args.id))
    return 0
