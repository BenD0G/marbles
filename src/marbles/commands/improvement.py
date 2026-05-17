"""Improvements: `improve`, `improvements`, `improvement close`.

An improvement is a friction note an agent attaches to a marble (or to no
marble at all). Improvements live in their own table with their own
open/closed lifecycle so they don't clutter the marble list.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from marbles import db, output
from marbles.commands._resolve import (
    fail,
    parse_marble_in_project,
    resolve_project,
)
from marbles.ids import format_improvement_id, parse_improvement_id


def register(subparsers: argparse._SubParsersAction) -> None:
    create = subparsers.add_parser(
        "improve", help="Record an improvement note (friction or idea)"
    )
    create.add_argument("description")
    create.add_argument(
        "--marble",
        help="Marble ID to link this improvement to (optional)",
    )
    create.set_defaults(func=run_create)

    list_p = subparsers.add_parser(
        "improvements", help="List open improvements"
    )
    list_p.add_argument(
        "--all-projects",
        action="store_true",
        dest="all_projects",
        help="Show improvements across all projects (default: current project)",
    )
    list_p.set_defaults(func=run_list)

    parent = subparsers.add_parser(
        "improvement", help="Manage a specific improvement"
    )
    action = parent.add_subparsers(dest="imp_action", metavar="<action>")
    close = action.add_parser("close", help="Close an open improvement")
    close.add_argument("id", help="Improvement ID, e.g. imp-3")
    close.set_defaults(func=run_close)

    def _no_action(_args: argparse.Namespace) -> int:
        parent.print_help()
        return 1

    parent.set_defaults(func=_no_action)


def run_create(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1

    description = args.description.strip()
    if not description:
        return fail("description must not be empty")

    marble_rowid = None
    if args.marble is not None:
        local_id = parse_marble_in_project(args.marble, project)
        if local_id is None:
            return 1
        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT rowid FROM marbles WHERE project = ? AND local_id = ?",
                (project, local_id),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return fail(f"marble {args.marble} does not exist.")
        marble_rowid = row["rowid"]

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn = db.connect()
    try:
        cursor = conn.execute(
            "INSERT INTO improvements (project, marble_id, description, "
            "status, created_at) VALUES (?, ?, ?, 'open', ?)",
            (project, marble_rowid, description, now),
        )
        conn.commit()
        new_id = format_improvement_id(cursor.lastrowid)
    finally:
        conn.close()

    print(output.confirm("Recorded improvement", new_id))
    return 0


def run_list(args: argparse.Namespace) -> int:
    if args.all_projects:
        sql = (
            "SELECT rowid, description, created_at, project "
            "FROM improvements WHERE status = 'open' ORDER BY rowid"
        )
        params: tuple = ()
    else:
        project = resolve_project()
        if project is None:
            return 1
        sql = (
            "SELECT rowid, description, created_at, project "
            "FROM improvements WHERE project = ? AND status = 'open' "
            "ORDER BY rowid"
        )
        params = (project,)

    conn = db.connect()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    items = [
        {
            "id": format_improvement_id(r["rowid"]),
            "created_at": r["created_at"],
            "description": _describe_row(r, args.all_projects),
        }
        for r in rows
    ]
    print(output.render_improvement_list(items))
    return 0


def _describe_row(row, all_projects: bool) -> str:
    if all_projects:
        return f"[{row['project']}] {row['description']}"
    return row["description"]


def run_close(args: argparse.Namespace) -> int:
    try:
        rowid = parse_improvement_id(args.id)
    except ValueError as exc:
        return fail(str(exc))

    project = resolve_project()
    if project is None:
        return 1

    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT project, status FROM improvements WHERE rowid = ?",
            (rowid,),
        ).fetchone()
        if row is None:
            return fail(f"improvement {args.id} does not exist.")
        if row["project"] != project:
            return fail(
                f"improvement {args.id} does not belong to this project "
                f"({project!r})."
            )
        if row["status"] == "closed":
            return fail(f"improvement {args.id} is already closed.")

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn.execute(
            "UPDATE improvements SET status = 'closed', closed_at = ? "
            "WHERE rowid = ?",
            (now, rowid),
        )
        conn.commit()
    finally:
        conn.close()

    print(output.confirm("Closed", args.id))
    return 0
