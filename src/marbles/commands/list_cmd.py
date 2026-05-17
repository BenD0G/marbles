"""`marbles list` — show marbles in the current project (default open + in_progress)."""

from __future__ import annotations

import argparse
import sys

from marbles import config, db, output
from marbles.ids import format_escalation_id, format_marble_id

_STATUS_CHOICES = ("open", "in_progress", "closed", "all")


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "list", help="List marbles in the current project"
    )
    parser.add_argument(
        "--status",
        choices=_STATUS_CHOICES,
        default=None,
        help="Filter by status (default: open + in_progress).",
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    try:
        project = config.current_project()
    except config.NotAMarblesProjectError as exc:
        sys.stderr.write(output.render_error(str(exc)) + "\n")
        return 1

    conn = db.connect()
    try:
        escalation_rows = conn.execute(
            "SELECT rowid, description FROM escalations "
            "WHERE project = ? AND status = 'open' ORDER BY rowid",
            (project,),
        ).fetchall()
        rows = _fetch_marbles(conn, project, args.status)
    finally:
        conn.close()

    if escalation_rows:
        print("Open escalations:")
        for r in escalation_rows:
            print(f"  {format_escalation_id(r['rowid'])}: {r['description']}")
        print()

    marbles = [
        {
            "id": format_marble_id(project, r["local_id"]),
            "status": r["status"],
            "title": r["title"],
        }
        for r in rows
    ]
    print(output.render_marble_list(marbles))
    return 0


def _fetch_marbles(conn, project: str, status_filter: str | None):
    base = "SELECT local_id, title, status FROM marbles WHERE project = ?"
    if status_filter is None:
        query = f"{base} AND status IN ('open', 'in_progress') ORDER BY local_id"
        params: tuple = (project,)
    elif status_filter == "all":
        query = f"{base} ORDER BY local_id"
        params = (project,)
    else:
        query = f"{base} AND status = ? ORDER BY local_id"
        params = (project, status_filter)
    return conn.execute(query, params).fetchall()
