"""`marbles update <id>` — change a marble's title or description."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from marbles import db, output, streams
from marbles.commands._resolve import (
    fail,
    parse_marble_in_project,
    resolve_project,
)


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "update",
        help="Update a marble's title or description",
    )
    parser.add_argument("id", help="Marble ID, e.g. marbles-3")
    parser.add_argument("--title")
    parser.add_argument("--description")
    parser.add_argument(
        "--step",
        metavar="<step-id>",
        help="Put it under a stream step, or 'none' to take it out.",
    )
    parser.add_argument(
        "--needs-you",
        dest="needs_you",
        metavar="<plain line>",
        help="It needs the human: the verb first, then what is at stake, in at most 20 plain words; '' clears it.",
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    local_id = parse_marble_in_project(args.id, project)
    if local_id is None:
        return 1

    if all(v is None for v in (args.title, args.description, args.step, args.needs_you)):
        return fail("nothing to update (pass --title, --description, --step or --needs-you)")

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

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sets.append("updated_at = ?")
    params.append(now)

    conn = db.connect()
    try:
        if args.step is not None:
            if args.step == "none":
                sets.insert(0, "step_id = NULL")
            else:
                step = streams.get_step(conn, project, args.step)
                if step is None:
                    return fail(f"--step {args.step} does not exist.")
                sets.insert(0, "step_id = ?")
                params.insert(0, step["rowid"])
        if args.needs_you is not None:
            line = args.needs_you.strip()
            if line:
                err = streams.plain_error(conn, project, line, "needs", "--needs-you")
                if err:
                    return fail(err)
            sets.insert(0, "needs_you = ?")
            params.insert(0, line or None)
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
