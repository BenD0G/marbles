"""`marbles search` and `marbles filepaths-grep` — substring lookups.

Both are scoped to the current project. `search` is case-insensitive over
title + description; `filepaths-grep` matches against the raw JSON
representation of the filepaths column (substrings that span list-element
boundaries can match in pathological cases — acceptable for a substring
search).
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

    g = subparsers.add_parser(
        "filepaths-grep",
        help="Find marbles whose filepaths contain a substring",
    )
    g.add_argument("substring")
    g.set_defaults(func=run_grep)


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

    _print_results(project, rows)
    return 0


def run_grep(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1

    pattern = f"%{args.substring}%"
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT local_id, title, status FROM marbles "
            "WHERE project = ? AND filepaths LIKE ? "
            "ORDER BY local_id",
            (project, pattern),
        ).fetchall()
    finally:
        conn.close()

    _print_results(project, rows)
    return 0


def _print_results(project: str, rows) -> None:
    marbles = [
        {
            "id": format_marble_id(project, r["local_id"]),
            "status": r["status"],
            "title": r["title"],
        }
        for r in rows
    ]
    print(output.render_marble_list(marbles))
