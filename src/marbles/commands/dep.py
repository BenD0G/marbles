"""`marbles dep add` / `marbles dep rm` — manage blocked-by edges."""

from __future__ import annotations

import argparse

from marbles import db
from marbles.commands._resolve import (
    fail,
    parse_marble_in_project,
    resolve_project,
)


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "dep", help="Manage blocked-by dependencies"
    )
    action = parser.add_subparsers(dest="dep_action", metavar="<action>")

    add = action.add_parser(
        "add",
        help="Add a dependency: <marble> is blocked by <blocked-by>",
    )
    add.add_argument("marble", help="The marble that is blocked")
    add.add_argument("blocked_by", metavar="blocked-by", help="The marble that blocks it")
    add.set_defaults(func=run_add)

    rm = action.add_parser(
        "rm", help="Remove a blocked-by dependency"
    )
    rm.add_argument("marble")
    rm.add_argument("blocked_by", metavar="blocked-by")
    rm.set_defaults(func=run_rm)

    def _no_action(_args: argparse.Namespace) -> int:
        parser.print_help()
        return 1

    parser.set_defaults(func=_no_action)


def run_add(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1

    marble_local = parse_marble_in_project(args.marble, project)
    if marble_local is None:
        return 1
    blocker_local = parse_marble_in_project(args.blocked_by, project)
    if blocker_local is None:
        return 1

    if marble_local == blocker_local:
        return fail("a marble cannot block itself")

    conn = db.connect()
    try:
        for raw, local_id in (
            (args.marble, marble_local),
            (args.blocked_by, blocker_local),
        ):
            row = conn.execute(
                "SELECT 1 FROM marbles WHERE project = ? AND local_id = ?",
                (project, local_id),
            ).fetchone()
            if row is None:
                return fail(f"marble {raw} does not exist.")

        existing = conn.execute(
            "SELECT 1 FROM deps WHERE project = ? AND marble_local_id = ? "
            "AND blocks_local_id = ?",
            (project, marble_local, blocker_local),
        ).fetchone()
        if existing is not None:
            return fail(
                f"{args.marble} is already blocked by {args.blocked_by}"
            )

        if _creates_cycle(conn, project, marble_local, blocker_local):
            return fail(
                "adding this dependency would create a cycle "
                f"({args.blocked_by} already transitively depends on {args.marble})."
            )

        conn.execute(
            "INSERT INTO deps (project, marble_local_id, blocks_local_id) "
            "VALUES (?, ?, ?)",
            (project, marble_local, blocker_local),
        )
        conn.commit()
    finally:
        conn.close()

    print(f"Added blocked-by: {args.marble} <- {args.blocked_by}")
    return 0


def run_rm(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1

    marble_local = parse_marble_in_project(args.marble, project)
    if marble_local is None:
        return 1
    blocker_local = parse_marble_in_project(args.blocked_by, project)
    if blocker_local is None:
        return 1

    conn = db.connect()
    try:
        cursor = conn.execute(
            "DELETE FROM deps WHERE project = ? AND marble_local_id = ? "
            "AND blocks_local_id = ?",
            (project, marble_local, blocker_local),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return fail(
                f"no dependency exists: {args.marble} is not blocked by "
                f"{args.blocked_by}"
            )
    finally:
        conn.close()

    print(f"Removed blocked-by: {args.marble} <- {args.blocked_by}")
    return 0


def _creates_cycle(
    conn, project: str, marble_local: int, blocker_local: int
) -> bool:
    """Walk the blocked-by graph from `blocker_local`; if we reach `marble_local`,
    inserting (marble blocked by blocker) would create a cycle.
    """
    visited: set[int] = set()
    stack = [blocker_local]
    while stack:
        current = stack.pop()
        if current == marble_local:
            return True
        if current in visited:
            continue
        visited.add(current)
        for row in conn.execute(
            "SELECT blocks_local_id FROM deps "
            "WHERE project = ? AND marble_local_id = ?",
            (project, current),
        ):
            stack.append(row["blocks_local_id"])
    return False
