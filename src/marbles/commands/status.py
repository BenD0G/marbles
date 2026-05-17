"""`marbles status` — show current project info and marble counts."""

from __future__ import annotations

import argparse
import sys

from marbles import config, db, output


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "status",
        help="Show current project, DB path, and marble counts by status",
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    try:
        project = config.current_project()
    except config.NotAMarblesProjectError as exc:
        sys.stderr.write(output.render_error(str(exc)) + "\n")
        return 1

    db_path = db.get_db_path()
    conn = db.connect()
    try:
        counts = {"open": 0, "in_progress": 0, "closed": 0}
        for row in conn.execute(
            "SELECT status, COUNT(*) AS n FROM marbles "
            "WHERE project = ? GROUP BY status",
            (project,),
        ):
            counts[row["status"]] = row["n"]
    finally:
        conn.close()

    lines = [
        f"Project: {project}",
        f"DB: {db_path}",
        "",
        f"Open: {counts['open']}",
        f"In progress: {counts['in_progress']}",
        f"Closed: {counts['closed']}",
    ]
    print("\n".join(lines))
    return 0
