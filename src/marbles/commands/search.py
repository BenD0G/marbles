"""`marbles search` — substring lookup over title + description.

Scoped to the current project. Case-insensitive.
"""

from __future__ import annotations

import argparse

from marbles import db, output
from marbles.commands._resolve import resolve_project
from marbles.ids import format_marble_id


def register(subparsers: argparse._SubParsersAction) -> None:
    s = subparsers.add_parser(
        "search",
        help="Find marbles by substring in title or description",
    )
    s.add_argument("query")
    s.set_defaults(func=run_search)


def run_search(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1

    pattern = f"%{args.query.lower()}%"
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT local_id, title, status FROM marbles "
            "WHERE project = ? "
            "AND (LOWER(title) LIKE ? OR LOWER(description) LIKE ?) "
            "ORDER BY local_id",
            (project, pattern, pattern),
        ).fetchall()
    finally:
        conn.close()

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
