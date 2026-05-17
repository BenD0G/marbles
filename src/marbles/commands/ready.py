"""`marbles ready` — list open marbles whose blockers are all closed."""

from __future__ import annotations

import argparse
import sys

from marbles import config, db, output
from marbles.ids import format_marble_id


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "ready",
        help="List open marbles with all blockers closed (ready to start)",
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    try:
        project = config.current_project()
    except config.NotAMarblesProjectError as exc:
        sys.stderr.write(output.render_error(str(exc)) + "\n")
        return 1

    query = """
        SELECT m.local_id, m.title, m.status
        FROM marbles m
        WHERE m.project = ?
          AND m.status = 'open'
          AND NOT EXISTS (
              SELECT 1 FROM deps d
              JOIN marbles b
                ON b.project = d.project AND b.local_id = d.blocks_local_id
              WHERE d.project = m.project
                AND d.marble_local_id = m.local_id
                AND b.status != 'closed'
          )
        ORDER BY m.local_id
    """

    conn = db.connect()
    try:
        rows = conn.execute(query, (project,)).fetchall()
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
